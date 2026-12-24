"""Server-derived scoped equipment workspace; actions still reauthorize at mutation."""
from fastapi import APIRouter, Depends, HTTPException, Path, Response
from sqlalchemy import text
from .auth import Principal, current_forest_principal
from .asu_sets import _SCOPE
from .forest_rbac import role_permits
from .device_provisioning import digest, _ACTIONS

from pydantic import BaseModel, ConfigDict
from typing import Literal

class EquipmentDeviceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key_id: str
    device: str
    status: str
    can_measure: bool
    can_approve: bool
    can_revoke: bool
    digest: str | None


class EquipmentSetResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    label: str
    can_register: bool
    devices: list[EquipmentDeviceResponse]
    devices_has_more: bool


class EquipmentWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[EquipmentSetResponse]
    has_more: bool
    simulated: Literal[True]
    physical_activation_authorized: Literal[False]


def make_equipment_workspace_router(engine, *, simulation: bool):
    router = APIRouter(prefix='/api/v1/forest/units/{unit_id}/equipment-workspace', tags=['virtual-equipment-workspace'])

    @router.get('', response_model=EquipmentWorkspaceResponse)
    def listing(response: Response, unit_id: str = Path(min_length=1,max_length=40), principal: Principal = Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        role=principal.role
        allowed={a for a,permission in _ACTIONS.items() if role_permits(role,permission)}
        measurement=role_permits(role,'measurement:read')
        health=role_permits(role,'device:health:read')
        if not simulation or not (allowed or measurement or health):
            raise HTTPException(403,'Equipment workspace not permitted')
        p=dict(org=principal.organization_id,unit=unit_id,actor=principal.user_id,role=role.value)
        with engine.begin() as c:
            if c.dialect.name=='sqlite': c.exec_driver_sql('BEGIN')
            elif c.dialect.name!='postgresql': raise HTTPException(503,'Unsupported database')
            sets=c.execute(text('SELECT s.id,s.label '+_SCOPE+' ORDER BY s.id LIMIT 101'),p).mappings().all()
            items=[]
            for s in sets[:100]:
                q={**p,'set':s['id']}
                actions={a for a in c.execute(text('''SELECT action FROM forest_device_admin_grants WHERE organization_id=:org AND unit_id=:unit AND set_id=:set AND user_id=:actor AND active=true'''),q).scalars() if a in allowed}
                devices=c.execute(text('''SELECT k.id AS key,k.actor_id AS operator,k.device,k.public_key_hex AS pub,k.active,r.digest,r.registered_by,r.approved_by,r.approved_at,r.revoked_by,r.revoked_at
                    FROM virtual_device_keys k LEFT JOIN virtual_device_provision_records r ON r.key_id=k.id
                    WHERE k.organization_id=:org AND k.unit_id=:unit AND k.set_id=:set ORDER BY k.device,k.id LIMIT 101'''),q).mappings().all()
                records=[]
                for d in devices[:100]:
                    valid=d['digest'] is not None and digest({**q,**d})==d['digest']
                    approved=valid and d['approved_by'] is not None and d['approved_at'] is not None and d['approved_by']!=d['registered_by']
                    revoked=d['revoked_by'] is not None or d['revoked_at'] is not None
                    records.append(dict(key_id=d['key'],device=d['device'],status='REVOKED' if revoked else 'UNVERIFIED' if not valid else 'APPROVED' if approved and d['active'] else 'INACTIVE' if approved else 'PENDING' if not d['active'] else 'UNVERIFIED',
                        # Historical signed receipts remain reviewable after terminal credential revocation.
                        # The read endpoint independently scopes and verifies receipts; revocation blocks new telemetry.
                        can_measure=bool(measurement and approved),
                        can_approve=bool('APPROVE' in actions and valid and not approved and not revoked and not d['active'] and d['registered_by']!=p['actor']),
                        can_revoke=bool('REVOKE' in actions and valid and not revoked),
                        digest=d['digest'] if actions and valid else None))
                items.append(dict(id=s['id'],label=s['label'],can_register='REGISTER' in actions,devices=records,devices_has_more=len(devices)>100))
        return {'items':items,'has_more':len(sets)>100,'simulated':True,'physical_activation_authorized':False}
    return router
