"""Scoped synthetic reception status, not hardware health or operational readiness."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy import text
from .auth import Principal, current_forest_principal
from .asu_sets import _SCOPE
from .forest_rbac import role_permits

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


def make_device_health_router(engine, *, simulation: bool):
    router = APIRouter(prefix='/api/v1/forest/units/{unit_id}/device-health', tags=['virtual-device-health'])

    @router.get('')
    def listing(unit_id: str = Path(min_length=1,max_length=40), principal: Principal = Depends(current_forest_principal)):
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
        return {'items':[{**dict(row),'status':reception_status(row['active'],row['last_received_at'],row['receipt_count'],now)} for row in rows[:300]],
                'has_more':len(rows)>300,'as_of':now.isoformat(),'fresh_seconds':FRESH_SECONDS,
                'simulated':True,'physical_health_verified':False,'physical_activation_authorized':False}
    return router
