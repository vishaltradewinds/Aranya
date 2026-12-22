"""Bounded synthetic observation intake. Never creates confirmed incidents."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Response
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime
from sqlalchemy import text
from .auth import Principal, Role, current_forest_principal
from .forest_rbac import role_permits

_SUBMIT_ROLES = frozenset({Role.FOREST_FIELD, Role.FOREST_CONTROL_ROOM, Role.FOREST_SUPERVISOR})
_AUTHORITY = """
SELECT 1 FROM forest_observation_grants a
JOIN forest_context_grants g ON g.organization_id=a.organization_id AND g.unit_id=a.unit_id AND g.user_id=a.user_id
JOIN forest_units f ON f.organization_id=a.organization_id AND f.id=a.unit_id
JOIN organizations o ON o.id=a.organization_id
JOIN users u ON u.id=a.user_id AND u.organization_id=a.organization_id
WHERE a.organization_id=:org AND a.unit_id=:unit AND a.user_id=:actor
AND u.role=:role AND o.org_type='FOREST_DEPARTMENT'
AND a.active=true AND g.active=true AND f.active=true AND u.active=true
"""
_INSERT = text("""
INSERT INTO wildfire_observations (id, organization_id, unit_id, submitted_by, client_event_id, kind, observed_at, received_at, note, payload_sha256, simulated)
VALUES (:id,:org,:unit,:actor,:event,:kind,:observed,:received,:note,:digest,true)
ON CONFLICT (organization_id,unit_id,submitted_by,client_event_id) DO NOTHING
""")
_GET = text("""
SELECT id, client_event_id, kind, observed_at, received_at, payload_sha256
FROM wildfire_observations WHERE organization_id=:org AND unit_id=:unit AND submitted_by=:actor AND client_event_id=:event
""")


class ObservationHistoryItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    client_event_id: str
    kind: Literal["SMOKE", "FLAME", "HEAT", "OTHER"]
    observed_at: AwareDatetime
    received_at: AwareDatetime
    note: str
    payload_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ObservationHistoryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unit_id: str
    draft_scope_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    items: list[ObservationHistoryItemResponse]
    has_more: bool
    simulated: Literal[True]
    operational_incident: Literal[False]


class ObservationReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    client_event_id: str
    kind: Literal["SMOKE", "FLAME", "HEAT", "OTHER"]
    observed_at: AwareDatetime
    received_at: AwareDatetime
    payload_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    simulated: Literal[True]
    status: Literal["OBSERVATION_ONLY"]


class ObservationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client_event_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
    kind: Literal["SMOKE", "FLAME", "HEAT", "OTHER"]
    observed_at: AwareDatetime
    note: str = Field(default="", max_length=1000)
    simulated: Literal[True]


def make_observation_router(engine, *, simulation: bool):
    router = APIRouter(prefix="/api/v1/wildfire", tags=["wildfire-observations"])

    @router.get("/units/{unit_id}/observations", response_model=ObservationHistoryResponse)
    def own_history(response: Response,
                    unit_id: str = Path(min_length=1, max_length=40),
                    principal: Principal = Depends(current_forest_principal)):
        response.headers["Cache-Control"] = "no-store"
        if not simulation or not role_permits(principal.role, 'observation:submit'):
            raise HTTPException(403, "Synthetic observation history not permitted")
        params = dict(org=principal.organization_id, unit=unit_id,
                      actor=principal.user_id, role=principal.role.value)
        with engine.begin() as connection:
            if connection.dialect.name == "postgresql":
                query = _AUTHORITY + " FOR SHARE OF a,g,f,o,u"
            elif connection.dialect.name == "sqlite":
                connection.exec_driver_sql("BEGIN")
                query = _AUTHORITY
            else:
                raise HTTPException(503, "Unsupported database")
            if connection.execute(text(query), params).first() is None:
                raise HTTPException(404, "Submission context not found")
            rows = connection.execute(text("""
                SELECT id, client_event_id, kind, observed_at, received_at, note, payload_sha256
                FROM wildfire_observations
                WHERE organization_id=:org AND unit_id=:unit AND submitted_by=:actor
                  AND simulated=true AND substr(client_event_id,1,7) <> 'signed:'
                ORDER BY received_at DESC,id DESC LIMIT 101
            """), params).mappings().all()
        scope_digest = sha256(json.dumps(
            {'contract':'ARANYA-OBSERVATION-DRAFT-SCOPE/1','organization_id':params['org'],
             'unit_id':params['unit'],'actor_id':params['actor'],'role':params['role']},
            sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()
        return dict(unit_id=unit_id, draft_scope_sha256=scope_digest, items=[dict(r) for r in rows[:100]],
                    has_more=len(rows)>100, simulated=True, operational_incident=False)

    @router.post("/units/{unit_id}/observations", status_code=201, response_model=ObservationReceiptResponse)
    def submit(payload: ObservationIn, response: Response,
               unit_id: str = Path(min_length=1, max_length=40),
               principal: Principal = Depends(current_forest_principal)):
        response.headers["Cache-Control"] = "no-store"
        if not simulation:
            raise HTTPException(403, "Simulation intake disabled")
        if not role_permits(principal.role, 'observation:submit'):
            raise HTTPException(403, "Submission not permitted")
        if payload.client_event_id.startswith("signed:"):
            raise HTTPException(422, "Reserved event identifier")
        observed = payload.observed_at.astimezone(timezone.utc).isoformat()
        canonical = {"kind": payload.kind, "observed_at": observed, "note": payload.note, "simulated": True}
        digest = sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        params = {"org": principal.organization_id, "unit": unit_id, "actor": principal.user_id,
                  "role": principal.role.value, "event": payload.client_event_id, "kind": payload.kind,
                  "observed": observed, "note": payload.note, "digest": digest,
                  "id": str(uuid4()), "received": datetime.now(timezone.utc).isoformat()}
        with engine.begin() as connection:
            dialect = connection.dialect.name
            if dialect == "postgresql":
                query = _AUTHORITY + " FOR SHARE OF a,g,f,o,u"
            elif dialect == "sqlite":
                connection.exec_driver_sql("BEGIN IMMEDIATE")
                query = _AUTHORITY
            else:
                raise HTTPException(503, "Unsupported database")
            if connection.execute(text(query), params).first() is None:
                raise HTTPException(404, "Submission context not found")
            connection.execute(_INSERT, params)
            row = dict(connection.execute(_GET, params).mappings().one())
            if row["payload_sha256"] != digest:
                raise HTTPException(409, "Event identifier already used with different content")
            if row["id"] != params["id"]:
                response.status_code = 200
        return {**row, "simulated": True, "status": "OBSERVATION_ONLY"}

    return router
