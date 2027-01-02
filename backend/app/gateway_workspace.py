"""Bounded gateway workspace. Historical receipt activity is not live health."""
from datetime import datetime,timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter,Depends,HTTPException,Response
from sqlalchemy import text
from .auth import Principal,current_forest_principal
from .forest_rbac import role_permits
from .gateway_diagnostics import Unit,ACTIONS,binding_digest,AUTH
from .signed_oem_diagnostics import verify_signed_capture
from .device_health import reception_status

from pydantic import BaseModel, ConfigDict
from typing import Literal
class GatewayReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run: str
    sequence: int
    received_at: datetime
    payload_sha256: str
    capture_sha256: str


class GatewayKeyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key_id: str
    gateway_id: str
    operator_id: str
    status: Literal["REVOKED", "APPROVED", "PENDING"]
    can_approve: bool
    can_revoke: bool
    binding_sha256: str | None
    latest_verified_receipt: GatewayReceiptResponse | None
    reception_status: Literal["KEY_INACTIVE", "HISTORICAL_TIME_UNKNOWN", "NO_RECEIPTS", "TIME_UNKNOWN", "RECENT_RECEIPT", "STALE_RECEIPT"]
    physical_connectivity: None
    edge_queue_depth: None
    physical_health_verified: Literal[False]


class GatewaySetResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    label: str
    can_register: bool
    keys: list[GatewayKeyResponse]
    keys_has_more: bool


class GatewayWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unit_id: str
    items: list[GatewaySetResponse]
    has_more: bool
    as_of: datetime
    simulated: Literal[True]
    physical_activation_authorized: Literal[False]
    physical_health_verified: Literal[False]


SCOPE="""SELECT s.id,s.label FROM forest_gateway_read_grants r
JOIN forest_asu_set_grants g ON (g.organization_id,g.unit_id,g.set_id,g.user_id)=(r.organization_id,r.unit_id,r.set_id,r.user_id)
JOIN forest_context_grants x ON (x.organization_id,x.unit_id,x.user_id)=(r.organization_id,r.unit_id,r.user_id)
JOIN forest_asu_sets s ON (s.organization_id,s.unit_id,s.id)=(r.organization_id,r.unit_id,r.set_id)
JOIN forest_units f ON (f.organization_id,f.id)=(r.organization_id,r.unit_id)
JOIN organizations o ON o.id=r.organization_id
JOIN users u ON u.id=r.user_id AND u.organization_id=r.organization_id
WHERE r.organization_id=:org AND r.unit_id=:unit AND r.user_id=:actor
AND u.role=:role AND o.org_type='FOREST_DEPARTMENT'
AND r.active AND g.active AND x.active AND s.active AND f.active AND u.active"""
LIMIT=10

def verify_latest(row,key):
    """Reverify stored signed fixture without reauthorizing historical delivery."""
    if row is None:return None
    try:
        result=verify_signed_capture({'payload_hex':row['payload_hex'],'signature_hex':row['signature_hex']},
            organization_id=key['organization_id'],unit_id=key['unit_id'],set_id=key['set_id'],
            actor_id=key['operator_id'],gateway_id=key['gateway_id'],key_id=key['key_id'],
            public_key=Ed25519PublicKey.from_public_bytes(bytes.fromhex(key['public_key_hex'])))
        cap=result['capture']
        if (result['payload_sha256'],cap['capture_sha256'],cap['scope']['run'],cap['sequence'])!=(
            row['payload_sha256'],row['capture_sha256'],row['run'],row['sequence']):
            raise ValueError('Receipt identity mismatch')
        return {k:row[k] for k in ('run','sequence','received_at','payload_sha256','capture_sha256')}
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError,OverflowError):
        raise HTTPException(409,'Historical gateway receipt integrity failure') from None

def make_gateway_workspace_router(engine,*,simulation:bool):
    router=APIRouter(prefix='/api/v1/forest/units/{unit_id}/gateway-workspace',tags=['synthetic-gateway-workspace'])
    @router.get('', response_model=GatewayWorkspaceResponse)
    def listing(unit_id:Unit,response:Response,principal:Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation or not role_permits(principal.role,'gateway:diagnostic-read'):
            raise HTTPException(403,'Gateway workspace not permitted')
        p=dict(org=principal.organization_id,unit=unit_id,actor=principal.user_id,role=principal.role.value)
        now=datetime.now(timezone.utc)
        items=[]
        with engine.begin() as c:
            if c.dialect.name=='sqlite':c.exec_driver_sql('BEGIN')
            elif c.dialect.name!='postgresql':raise HTTPException(503,'Unsupported database')
            lock=' FOR SHARE OF r,g,x,s,f,o,u' if c.dialect.name=='postgresql' else ''
            sets=c.execute(text(SCOPE+' ORDER BY s.id LIMIT 11'+lock),p).mappings().all()
            for s in sets[:LIMIT]:
                q={**p,'set':s['id']}
                actions=set()
                for action in ('REGISTER','APPROVE','REVOKE'):
                    if role_permits(principal.role,ACTIONS[action]):
                        current=c.execute(text(AUTH),{**q,'action':action}).scalar_one_or_none()
                        if current==p['role']:actions.add(action)
                keys=c.execute(text("""SELECT * FROM forest_gateway_keys
                    WHERE organization_id=:org AND unit_id=:unit AND set_id=:set
                    ORDER BY key_id LIMIT 11"""),q).mappings().all()
                records=[]
                for k in keys[:LIMIT]:
                    valid=binding_digest(k)==k['binding_sha256']
                    approved=bool(valid and k['approved_by'] and k['approved_at'] and k['approved_by']!=k['registered_by'])
                    revoked=k['revoked_by'] is not None or k['revoked_at'] is not None
                    if not valid or bool(k['approved_by'])!=bool(k['approved_at']) or bool(k['revoked_by'])!=bool(k['revoked_at']):
                        raise HTTPException(409,'Gateway binding integrity failure')
                    latest=c.execute(text("""SELECT * FROM forest_gateway_diagnostic_receipts
                        WHERE key_id=:key ORDER BY received_at DESC,run DESC,sequence DESC LIMIT 1"""),
                        {'key':k['key_id']}).mappings().one_or_none()
                    evidence=verify_latest(latest,k)
                    records.append(dict(key_id=k['key_id'],gateway_id=k['gateway_id'],
                        operator_id=k['operator_id'],status='REVOKED' if revoked else 'APPROVED' if approved else 'PENDING',
                        can_approve=bool('APPROVE' in actions and not revoked and not approved and k['registered_by']!=p['actor']),
                        can_revoke=bool('REVOKE' in actions and not revoked),
                        binding_sha256=k['binding_sha256'] if actions else None,
                        latest_verified_receipt=evidence,
                        reception_status=reception_status(approved and not revoked,evidence['received_at'] if evidence else None,int(evidence is not None),now),
                        physical_connectivity=None,edge_queue_depth=None,physical_health_verified=False))
                items.append(dict(id=s['id'],label=s['label'],can_register='REGISTER' in actions,
                    keys=records,keys_has_more=len(keys)>LIMIT))
        return dict(unit_id=unit_id,items=items,has_more=len(sets)>LIMIT,as_of=now.isoformat(),
            simulated=True,physical_activation_authorized=False,physical_health_verified=False)
    return router
