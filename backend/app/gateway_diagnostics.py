"""Scoped synthetic gateway lifecycle and canonical diagnostic-only receipts.

No operational telemetry, observations, physical activation or device-key
authority is granted. Gateway grants are explicit and initially absent.
"""
from datetime import datetime,timezone
from hashlib import sha256
from typing import Annotated, Literal
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter,Depends,HTTPException,Path,Response
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from .auth import Principal,current_forest_principal
from .forest_rbac import role_permits
from .signed_oem_diagnostics import verify_signed_capture,MAX_PAYLOAD
from .oem_interoperability import canonical

ACTIONS={'REGISTER':'gateway:register-test','APPROVE':'gateway:approve-test',
         'REVOKE':'gateway:revoke-test','SUBMIT':'gateway:diagnostic-submit'}
AUTH="""SELECT u.role FROM forest_gateway_grants q
JOIN forest_asu_set_grants g ON (g.organization_id,g.unit_id,g.set_id,g.user_id)=(q.organization_id,q.unit_id,q.set_id,q.user_id)
JOIN forest_context_grants x ON (x.organization_id,x.unit_id,x.user_id)=(q.organization_id,q.unit_id,q.user_id)
JOIN forest_asu_sets s ON (s.organization_id,s.unit_id,s.id)=(q.organization_id,q.unit_id,q.set_id)
JOIN forest_units f ON (f.organization_id,f.id)=(q.organization_id,q.unit_id)
JOIN organizations o ON o.id=q.organization_id
JOIN users u ON u.id=q.user_id AND u.organization_id=q.organization_id
WHERE q.organization_id=:org AND q.unit_id=:unit AND q.set_id=:set
AND q.user_id=:actor AND q.action=:action AND q.active=true
AND g.active=true AND x.active=true AND s.active=true AND f.active=true
AND u.active=true AND o.org_type='FOREST_DEPARTMENT'"""
BINDING=('key_id','organization_id','unit_id','set_id','operator_id','gateway_id','public_key_hex')
Unit=Annotated[str,Path(pattern=r'^[A-Za-z0-9_-]{1,40}$')]
SetId=Annotated[str,Path(pattern=r'^[A-Za-z0-9_-]{1,36}$')]
KeyId=Annotated[str,Path(pattern=r'^[a-z0-9-]{1,36}$')]

class RegisterIn(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    key_id:str=Field(pattern=r'^[a-z0-9-]{1,36}$')
    operator_id:str=Field(pattern=r'^[A-Za-z0-9_-]{1,40}$')
    gateway_id:str=Field(pattern=r'^[A-Za-z0-9_-]{1,40}$')
    public_key_hex:str=Field(pattern=r'^[0-9a-f]{64}$')

class DecisionIn(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    binding_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')

class DiagnosticIn(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    payload_hex:str=Field(min_length=2,max_length=2*MAX_PAYLOAD,pattern=r'^[0-9a-f]+$')
    signature_hex:str=Field(pattern=r'^[0-9a-f]{128}$')

class GatewayKeyReceiptResponse(BaseModel):
    model_config=ConfigDict(extra='forbid')
    key_id: str
    organization_id: str
    unit_id: str
    set_id: str
    operator_id: str
    gateway_id: str
    public_key_hex: str
    binding_sha256: str
    registered_by: str
    registered_at: str
    approved_by: str | None
    approved_at: str | None
    revoked_by: str | None
    revoked_at: str | None
    test_approved: bool
    simulated: Literal[True]
    physical_activation_authorized: Literal[False]


class GatewayDiagnosticReceiptResponse(BaseModel):
    model_config=ConfigDict(extra='forbid')
    key_id: str
    run: str
    sequence: int
    payload_sha256: str
    capture_sha256: str
    received_at: str
    organization_id: str
    unit_id: str
    set_id: str
    actor_id: str
    gateway_id: str
    status: Literal['DIAGNOSTIC_FIXTURE_ONLY']
    simulated: Literal[True]
    credential_registry_checked: Literal[True]
    current_authorization_verified: Literal[True]
    physical_units_tested: Literal[0]
    observation_id: None
    operational_ingestion_authorized: Literal[False]
    scientific_use_authorized: Literal[False]
    physical_activation_authorized: Literal[False]


def binding_digest(row):
    return sha256(canonical({k:row[k] for k in BINDING}).encode('ascii')).hexdigest()

def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')

def make_gateway_router(engine,*,simulation:bool):
    router=APIRouter(prefix='/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/gateway-keys',
        tags=['synthetic-gateway-diagnostics'])

    def authorize(c,p,action,expected_role=None):
        lock=' FOR SHARE OF q,g,x,s,f,o,u' if c.dialect.name=='postgresql' else ''
        actual=c.execute(text(AUTH+lock),{**p,'action':action}).scalar_one_or_none()
        if not role_permits(actual,ACTIONS[action]) or (expected_role is not None and actual!=expected_role):
            raise HTTPException(404,'Gateway authorization context not found')

    def scope(c,principal,unit,set_id,action):
        if not simulation or not role_permits(principal.role,ACTIONS[action]):
            raise HTTPException(403,'Synthetic gateway action not permitted')
        if c.dialect.name=='sqlite':c.exec_driver_sql('BEGIN IMMEDIATE')
        elif c.dialect.name!='postgresql':raise HTTPException(503,'Unsupported database')
        p=dict(org=principal.organization_id,unit=unit,set=set_id,actor=principal.user_id)
        authorize(c,p,action,principal.role.value)
        return p

    def load(c,p,*,write=False):
        lock=(' FOR UPDATE' if write else ' FOR SHARE') if c.dialect.name=='postgresql' else ''
        row=c.execute(text("""SELECT * FROM forest_gateway_keys WHERE key_id=:key
            AND organization_id=:org AND unit_id=:unit AND set_id=:set"""+lock),p).mappings().one_or_none()
        if row is None:raise HTTPException(404,'Gateway key not found')
        if binding_digest(row)!=row['binding_sha256']:
            raise HTTPException(409,'Gateway binding integrity failure')
        return row

    def key_receipt(row):
        # Explicit response projection: internal database probe/locking columns
        # must never leak into the strict public receipt contract.
        fields=('key_id','organization_id','unit_id','set_id','operator_id','gateway_id',
            'public_key_hex','binding_sha256','registered_by','registered_at',
            'approved_by','approved_at','revoked_by','revoked_at')
        return {**{field:row[field] for field in fields},
            'test_approved':row['approved_by'] is not None and row['revoked_by'] is None,
            'simulated':True,'physical_activation_authorized':False}

    @router.post('',status_code=201,response_model=GatewayKeyReceiptResponse)
    def register(unit_id:Unit,set_id:SetId,payload:RegisterIn,principal:Principal=Depends(current_forest_principal)):
        try:
            with engine.begin() as c:
                p=scope(c,principal,unit_id,set_id,'REGISTER')
                authorize(c,{**p,'actor':payload.operator_id},'SUBMIT')
                row={**payload.model_dump(),'organization_id':p['org'],'unit_id':p['unit'],'set_id':p['set']}
                row.update(binding_sha256=binding_digest(row),registered_by=p['actor'],registered_at=now())
                c.execute(text("""INSERT INTO forest_gateway_keys
                    (key_id,organization_id,unit_id,set_id,operator_id,gateway_id,public_key_hex,binding_sha256,registered_by,registered_at)
                    VALUES (:key_id,:organization_id,:unit_id,:set_id,:operator_id,:gateway_id,:public_key_hex,:binding_sha256,:registered_by,:registered_at)"""),row)
                return key_receipt(load(c,{**p,'key':payload.key_id}))
        except IntegrityError:
            raise HTTPException(409,'Gateway key identity or public key already registered') from None

    @router.post('/{key_id}/approve-test',response_model=GatewayKeyReceiptResponse)
    def approve(unit_id:Unit,set_id:SetId,key_id:KeyId,payload:DecisionIn,principal:Principal=Depends(current_forest_principal)):
        with engine.begin() as c:
            p=scope(c,principal,unit_id,set_id,'APPROVE');p['key']=key_id
            row=load(c,p,write=True)
            if row['binding_sha256']!=payload.binding_sha256 or row['approved_by'] is not None or row['revoked_by'] is not None or row['registered_by']==p['actor']:
                raise HTTPException(409,'Gateway approval not permitted')
            authorize(c,{**p,'actor':row['registered_by']},'REGISTER')
            authorize(c,{**p,'actor':row['operator_id']},'SUBMIT')
            c.execute(text('UPDATE forest_gateway_keys SET approved_by=:actor,approved_at=:now WHERE key_id=:key'),
                {**p,'now':now()})
            return key_receipt(load(c,p,write=True))

    @router.post('/{key_id}/revoke-test',response_model=GatewayKeyReceiptResponse)
    def revoke(unit_id:Unit,set_id:SetId,key_id:KeyId,payload:DecisionIn,principal:Principal=Depends(current_forest_principal)):
        with engine.begin() as c:
            p=scope(c,principal,unit_id,set_id,'REVOKE');p['key']=key_id
            row=load(c,p,write=True)
            if row['binding_sha256']!=payload.binding_sha256 or row['revoked_by'] is not None:
                raise HTTPException(409,'Gateway revocation not permitted')
            c.execute(text('UPDATE forest_gateway_keys SET revoked_by=:actor,revoked_at=:now WHERE key_id=:key'),
                {**p,'now':now()})
            return key_receipt(load(c,p,write=True))

    @router.post('/{key_id}/diagnostics',status_code=201,response_model=GatewayDiagnosticReceiptResponse)
    def ingest(unit_id:Unit,set_id:SetId,key_id:KeyId,payload:DiagnosticIn,response:Response,
               principal:Principal=Depends(current_forest_principal)):
        with engine.begin() as c:
            p=scope(c,principal,unit_id,set_id,'SUBMIT');p['key']=key_id
            row=load(c,p)
            if row['operator_id']!=p['actor'] or row['approved_by'] is None or row['approved_at'] is None or row['approved_by']==row['registered_by'] or row['revoked_by'] is not None or row['revoked_at'] is not None:
                raise HTTPException(401,'Gateway credentials not approved')
            try:
                verified=verify_signed_capture(payload.model_dump(),organization_id=p['org'],unit_id=p['unit'],
                    set_id=p['set'],actor_id=p['actor'],gateway_id=row['gateway_id'],key_id=key_id,
                    public_key=Ed25519PublicKey.from_public_bytes(bytes.fromhex(row['public_key_hex'])))
            except ValueError:
                raise HTTPException(401,'Invalid diagnostic credentials or evidence') from None
            capture=verified['capture']
            event=dict(key_id=key_id,run=capture['scope']['run'],sequence=capture['sequence'],
                **payload.model_dump(),payload_sha256=verified['payload_sha256'],
                capture_sha256=capture['capture_sha256'],received_at=now())
            inserted=c.execute(text("""INSERT INTO forest_gateway_diagnostic_receipts
                (key_id,run,sequence,payload_hex,signature_hex,payload_sha256,capture_sha256,received_at)
                VALUES (:key_id,:run,:sequence,:payload_hex,:signature_hex,:payload_sha256,:capture_sha256,:received_at)
                ON CONFLICT (key_id,run,sequence) DO NOTHING"""),event).rowcount
            old=c.execute(text("""SELECT * FROM forest_gateway_diagnostic_receipts WHERE
                key_id=:key_id AND run=:run AND sequence=:sequence"""),event).mappings().one()
            if any(old[k]!=event[k] for k in event if k!='received_at'):
                raise HTTPException(409,'Diagnostic event identity conflict')
            if inserted!=1:response.status_code=200
            return {**{k:old[k] for k in ('key_id','run','sequence','payload_sha256','capture_sha256','received_at')},
                'organization_id':p['org'],'unit_id':p['unit'],'set_id':p['set'],
                'actor_id':p['actor'],'gateway_id':row['gateway_id'],
                'status':'DIAGNOSTIC_FIXTURE_ONLY','simulated':True,
                'credential_registry_checked':True,'current_authorization_verified':True,
                'physical_units_tested':0,'observation_id':None,'operational_ingestion_authorized':False,
                'scientific_use_authorized':False,'physical_activation_authorized':False}
    return router
