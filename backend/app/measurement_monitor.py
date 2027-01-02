"""Read a bounded synthetic measurement projection from canonical signed receipts."""
from hashlib import sha256
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy import text
from .auth import Principal, current_forest_principal
from .asu_sets import _SCOPE
from .forest_rbac import role_permits
from .device_provisioning import digest as provisioning_digest
from .virtual_signed_intake import SET_DOMAIN, SetSignedPayload

from typing import Literal, Any
from pydantic import BaseModel, ConfigDict


class MeasurementFrameResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sequence: int
    observed_at: str
    received_at: str | None
    payload_sha256: str
    measurements: list[dict[str, Any]]


class GatewayDiagnosticFrameResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sequence: int
    observed_at: str
    received_at: str | None
    payload_sha256: str
    infrastructure_diagnostics: dict[str, Any]


class MeasurementPageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[MeasurementFrameResponse]
    diagnostics: list[GatewayDiagnosticFrameResponse]
    scanned: int
    has_more: bool
    next_after: int | None
    set_id: str
    key_id: str
    device: Literal["camera-01", "gas-01", "weather-01"]
    run: str
    credential_active: bool
    simulated: Literal[True]
    physical_calibration_verified: Literal[False]
    physical_activation_authorized: Literal[False]



def project(row, binding, p):
    raw = bytes.fromhex(row['payload_hex'])
    payload = SetSignedPayload.model_validate_json(raw)
    expected = (p['org'], p['unit'], p['set'], p['key'], binding['operator'], binding['device'], p['run'], row['sequence'])
    actual = (payload.organization_id, payload.unit_id, payload.set_id, payload.key_id, payload.actor_id, payload.frame.device, payload.frame.run, payload.frame.sequence)
    if actual != expected or raw != payload.canonical() or sha256(raw).hexdigest() != row['payload_sha256']:
        raise ValueError('Receipt binding mismatch')
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(binding['pub'])).verify(bytes.fromhex(row['signature_hex']), SET_DOMAIN + raw)
    if payload.frame.infrastructure_diagnostics is not None:
        if row['observation_id'] is not None:
            raise ValueError('Unexpected diagnostic observation')
        return {'sequence':row['sequence'],'observed_at':payload.frame.observed_at.isoformat(),
                'received_at':row['received_at'],'payload_sha256':row['payload_sha256'],
                'measurements':[],
                'infrastructure_diagnostics':payload.frame.infrastructure_diagnostics.model_dump(mode='json')}
    if payload.frame.measurements is None:
        return None
    if row['observation_id'] is not None:
        raise ValueError('Unexpected numeric observation')
    return {'sequence':row['sequence'], 'observed_at':payload.frame.observed_at.isoformat(),
            'received_at':row['received_at'], 'payload_sha256':row['payload_sha256'],
            'measurements':[m.model_dump(mode='json') for m in payload.frame.measurements]}


def make_measurement_router(engine, *, simulation: bool):
    router = APIRouter(prefix='/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/devices/{key_id}/measurements', tags=['virtual-measurements'])

    @router.get('', response_model=MeasurementPageResponse)
    def listing(response: Response, unit_id: str = Path(min_length=1,max_length=40),
                set_id: str = Path(pattern=r'^[A-Za-z0-9_-]{1,36}$'),
                key_id: str = Path(pattern=r'^[a-z0-9-]{1,36}$'),
                run: str = Query(pattern=r'^[a-z0-9-]{1,20}$'),
                after: int = Query(default=0,ge=0,le=10000),
                limit: int = Query(default=100,ge=1,le=100),
                principal: Principal = Depends(current_forest_principal)):
        response.headers['Cache-Control'] = 'no-store'
        if not simulation or not role_permits(principal.role,'measurement:read'):
            raise HTTPException(403,'Synthetic measurement access not permitted')
        p = dict(org=principal.organization_id,unit=unit_id,set=set_id,key=key_id,actor=principal.user_id,role=principal.role.value,run=run,after=after,limit=limit+1)
        with engine.begin() as c:
            if c.dialect.name=='sqlite':
                c.exec_driver_sql('BEGIN')
                lock=''
            elif c.dialect.name=='postgresql': lock=' FOR SHARE OF s,p,g,f,o,u,k,r'
            else: raise HTTPException(503,'Unsupported database')
            scope = _SCOPE.replace('WHERE s.organization_id', '''JOIN virtual_device_keys k ON (k.organization_id,k.unit_id,k.set_id)=(s.organization_id,s.unit_id,s.id)
JOIN virtual_device_provision_records r ON r.key_id=k.id
WHERE s.organization_id''',1)
            binding = c.execute(text('SELECT k.actor_id AS operator,k.device,k.public_key_hex AS pub,k.active,r.digest,r.approved_by,r.revoked_by '+scope+''' AND s.id=:set AND k.id=:key
AND r.approved_by IS NOT NULL AND r.approved_at IS NOT NULL AND r.approved_by<>r.registered_by'''+lock),p).mappings().one_or_none()
            if binding is None: raise HTTPException(404,'Measurement context not found')
            if provisioning_digest({**p,**binding}) != binding['digest']:
                raise HTTPException(409,'Measurement binding integrity failure')
            rows=c.execute(text('''SELECT sequence,payload_hex,signature_hex,payload_sha256,observation_id,received_at FROM virtual_signed_events
WHERE key_id=:key AND run=:run AND sequence>:after ORDER BY sequence LIMIT :limit'''),p).mappings().all()
            try:
                projections=[item for row in rows[:limit] if (item:=project(row,binding,p)) is not None]
                items=[item for item in projections if 'infrastructure_diagnostics' not in item]
                diagnostics=[{k:v for k,v in item.items() if k!='measurements'} for item in projections if 'infrastructure_diagnostics' in item]
            except (ValueError,TypeError,InvalidSignature,OverflowError):
                raise HTTPException(409,'Measurement receipt integrity failure') from None
        return {'items':items,'diagnostics':diagnostics,'scanned':len(rows[:limit]),'has_more':len(rows)>limit,
                'next_after':rows[limit-1]['sequence'] if len(rows)>limit else None,
                'set_id':set_id,'key_id':key_id,'device':binding['device'],'run':run,
                'credential_active':bool(binding['active']) and binding['revoked_by'] is None,
                'simulated':True,'physical_calibration_verified':False,'physical_activation_authorized':False}
    return router
