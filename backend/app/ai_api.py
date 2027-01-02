"""Commercial intent assistance only; no departmental or operational authority."""
from __future__ import annotations

import time
from collections import deque
from threading import BoundedSemaphore, Lock
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from .auth import Principal
from .commercial_identity import active_commercial_principal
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


class AIHealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service: Literal["aranya-ai"]
    mode: Literal["local-first"]


class MutationScopeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["transition", "review", "handover"]
    object_id: str


class CommercialSessionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str
    organization_id: str
    role: str
    access_profile: Literal["EPOCH_READ_ONLY", "EPOCH_SCOPED_WRITE"] | None = None
    mutation_enabled: bool | None = None
    session_expires: int | float | None = None
    mutation_scope: MutationScopeResponse | None = None


class IntentResultResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent_type: Literal["I_HAVE", "I_NEED", "I_CAN", "I_WANT_TO_CONNECT", "UNKNOWN"]
    object: str | None
    quantity: str | None
    location: str | None
    goal: str | None
    language: str
    confidence: float
    missing_questions: list[str]
    journey_key: str
    next_action: str


class AIInterpretationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str
    model: str
    mode: Literal["local"]
    available: bool
    reply: str
    error: str | None = None


class AdvisoryJourneyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str
    state: Literal["INTENT_IDENTIFIED"]
    next_action: str
    questions: list[str]


class AIUnderstandResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: IntentResultResponse
    ai: AIInterpretationResponse
    advisory_only: Literal[True]
    journey: AdvisoryJourneyResponse


class UnderstandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=4000)
    context: IntentContext = Field(default_factory=IntentContext)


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


@router.get("/health", response_model=AIHealthResponse)
def ai_health():
    return {"service": "aranya-ai", "mode": "local-first"}


@router.get("/session", response_model=CommercialSessionResponse, response_model_exclude_none=True)
def commercial_session(response: Response, principal: Principal = Depends(active_commercial_principal)):
    """Current identity check only; does not issue or refresh credentials."""
    body={"user_id":principal.user_id,"organization_id":principal.organization_id,
          "role":principal.role.value}
    if principal.identity_epoch is not None:
        from .db import RUNTIME
        from .commercial_transition_runtime import epoch_write_capability
        capability=epoch_write_capability(RUNTIME,principal)
        body.update(access_profile="EPOCH_SCOPED_WRITE" if capability else "EPOCH_READ_ONLY",
                    mutation_enabled=bool(capability),session_expires=principal.session_expires)
        if capability:
            body["mutation_scope"]=capability
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return body


@router.post("/understand", response_model=AIUnderstandResponse)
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
