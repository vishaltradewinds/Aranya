"""Scoped synthetic reception status, not hardware health or operational readiness."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Path, Response
from sqlalchemy import text
from .auth import Principal, current_forest_principal
from .asu_sets import _SCOPE
from .forest_rbac import role_permits

from typing import Literal
from pydantic import BaseModel, ConfigDict
class DeviceHealthItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key_id: str
    device: str
    active: bool
    set_id: str
    set_label: str
    last_received_at: datetime | None
    receipt_count: int
    status: Literal["KEY_INACTIVE", "HISTORICAL_TIME_UNKNOWN", "NO_RECEIPTS", "TIME_UNKNOWN", "RECENT_RECEIPT", "STALE_RECEIPT"]


class DeviceContinuityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    basis: Literal["VISIBLE_SYNTHETIC_RECEIPTS_ONLY"]
    visible_device_count: int
    partial_scope: bool
    reception_counts: dict[str, int]
    state: Literal["NO_VISIBLE_DEVICES", "RECEPTION_REVIEW_REQUIRED", "RECENT_RECEIPTS_IN_VISIBLE_SCOPE"]
    physical_connectivity: None
    power_supply: None
    battery_charge_percent: None
    edge_queue_depth: None
    maintenance_required: None
    physical_health_verified: Literal[False]
    operational_readiness_verified: Literal[False]


class DeviceHealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[DeviceHealthItemResponse]
    continuity: DeviceContinuityResponse
    has_more: bool
    as_of: datetime
    fresh_seconds: int
    simulated: Literal[True]
    physical_health_verified: Literal[False]
    physical_activation_authorized: Literal[False]


FRESH_SECONDS = 300  # Lab display threshold, not a field SLA.


def reception_status(active, last, count, now):
    if not active:
        return 'KEY_INACTIVE'
    if last is None:
        return 'HISTORICAL_TIME_UNKNOWN' if count else 'NO_RECEIPTS'
    try:
        stamp = datetime.fromisoformat(last)
        if stamp.utcoffset() is None or stamp > now:
            return 'TIME_UNKNOWN'
        return 'RECENT_RECEIPT' if (now-stamp).total_seconds() <= FRESH_SECONDS else 'STALE_RECEIPT'
    except (ValueError, TypeError, OverflowError):
        return 'TIME_UNKNOWN'


STATUS_GROUPS = ('KEY_INACTIVE','HISTORICAL_TIME_UNKNOWN','NO_RECEIPTS','TIME_UNKNOWN','RECENT_RECEIPT','STALE_RECEIPT')


def continuity_summary(items, has_more):
    """Summarize only visible rows; never extrapolate a partial or empty scope."""
    counts={status:0 for status in STATUS_GROUPS}
    for item in items:
        counts[item['status']]+=1
    return {
        'basis':'VISIBLE_SYNTHETIC_RECEIPTS_ONLY',
        'visible_device_count':len(items),
        'partial_scope':has_more,
        'reception_counts':counts,
        'state':'NO_VISIBLE_DEVICES' if not items else 'RECEPTION_REVIEW_REQUIRED'
            if any(counts[s] for s in STATUS_GROUPS if s!='RECENT_RECEIPT')
            else 'RECENT_RECEIPTS_IN_VISIBLE_SCOPE',
        'physical_connectivity':None,
        'power_supply':None,
        'battery_charge_percent':None,
        'edge_queue_depth':None,
        'maintenance_required':None,
        'physical_health_verified':False,
        'operational_readiness_verified':False,
    }


def make_device_health_router(engine, *, simulation: bool):
    router = APIRouter(prefix='/api/v1/forest/units/{unit_id}/device-health', tags=['virtual-device-health'])

    @router.get('', response_model=DeviceHealthResponse)
    def listing(response: Response, unit_id: str = Path(min_length=1,max_length=40), principal: Principal = Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation or not role_permits(principal.role, 'device:health:read'):
            raise HTTPException(403, 'Synthetic reception status not permitted')
        p = dict(org=principal.organization_id,unit=unit_id,actor=principal.user_id,role=principal.role.value)
        with engine.connect() as c:
            if c.dialect.name not in {'sqlite','postgresql'}:
                raise HTTPException(503,'Unsupported database')
            rows = c.execute(text('''SELECT k.id AS key_id,k.device,k.active,s.id AS set_id,s.label AS set_label,
                (SELECT MAX(e.received_at) FROM virtual_signed_events e WHERE e.key_id=k.id) AS last_received_at,
                (SELECT COUNT(*) FROM virtual_signed_events e WHERE e.key_id=k.id) AS receipt_count
                FROM (SELECT s.organization_id,s.unit_id,s.id,s.label '''+_SCOPE+''') s
                JOIN virtual_device_keys k ON (k.organization_id,k.unit_id,k.set_id)=(s.organization_id,s.unit_id,s.id)
                ORDER BY s.id,k.device,k.id LIMIT 301'''),p).mappings().all()
        now=datetime.now(timezone.utc)
        items=[{**dict(row),'status':reception_status(row['active'],row['last_received_at'],row['receipt_count'],now)} for row in rows[:300]]
        return {'items':items,'continuity':continuity_summary(items,len(rows)>300),
                'has_more':len(rows)>300,'as_of':now.isoformat(),'fresh_seconds':FRESH_SECONDS,
                'simulated':True,'physical_health_verified':False,'physical_activation_authorized':False}
    return router
