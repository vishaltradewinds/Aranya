"""Commercial intent assistance only; no departmental or operational authority."""
from __future__ import annotations

import time
from collections import deque
from threading import BoundedSemaphore, Lock
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .auth import Principal, current_principal
from .ai_gateway import interpret
from .intent import understand

router = APIRouter(prefix="/api/v1/ai", tags=["ai"])
_requests: dict[tuple[str, str], deque[float]] = {}
_rate_lock = Lock()
_slots = BoundedSemaphore(2)
WINDOW_SECONDS = 60
MAX_REQUESTS = 30
MAX_IDENTITIES = 1024


class IntentContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selected_intent: Literal["have", "need", "can", "connect"] | None = None
    language: Literal["auto", "hi", "en", "hi-IN", "en-IN"] = "auto"


class UnderstandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=4000)
    context: IntentContext = Field(default_factory=IntentContext)


def active_commercial_principal(principal: Principal = Depends(current_principal)) -> Principal:
    # Use the current authoritative identity record, not only the JWT claims.
    from .db import engine
    try:
        with engine.connect() as connection:
            row = connection.execute(text("""
                SELECT 1 FROM users u JOIN organizations o ON o.id=u.organization_id
                WHERE u.id=:user AND u.organization_id=:org AND u.role=:role
                  AND u.active=true AND o.org_type <> 'FOREST_DEPARTMENT'
            """), {"user": principal.user_id, "org": principal.organization_id,
                   "role": principal.role.value}).first()
    except SQLAlchemyError:
        raise HTTPException(503, "Identity validation unavailable") from None
    if row is None:
        raise HTTPException(403, "Current commercial identity required")
    return principal


def _rate_limit(principal: Principal) -> None:
    key = (principal.organization_id, principal.user_id)
    now = time.monotonic()
    with _rate_lock:
        bucket = _requests.get(key)
        if bucket is None:
            for identity, history in list(_requests.items()):
                if not history or now - history[-1] >= WINDOW_SECONDS:
                    del _requests[identity]
            if len(_requests) >= MAX_IDENTITIES:
                raise HTTPException(429, "AI capacity reached")
            bucket = _requests[key] = deque()
        while bucket and now - bucket[0] >= WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= MAX_REQUESTS:
            raise HTTPException(429, "Too many AI requests")
        bucket.append(now)


@router.get("/health")
def ai_health():
    return {"service": "aranya-ai", "mode": "local-first"}


@router.post("/understand")
def ai_understand(payload: UnderstandRequest,
                  principal: Principal = Depends(active_commercial_principal)):
    _rate_limit(principal)
    if not _slots.acquire(blocking=False):
        raise HTTPException(503, "AI capacity temporarily unavailable")
    try:
        context = payload.context.model_dump(exclude_none=True)
        parsed = understand(payload.message, context)
        ai = interpret(payload.message, {**context, "structured_intent": parsed.as_dict()})
        return {
            "intent": parsed.as_dict(),
            "ai": ai,
            "advisory_only": True,
            "journey": {
                "key": parsed.journey_key,
                "state": "INTENT_IDENTIFIED",
                "next_action": parsed.next_action,
                "questions": list(parsed.missing_questions),
            },
        }
    finally:
        _slots.release()
