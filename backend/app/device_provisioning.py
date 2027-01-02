"""Register inactive synthetic device keys, independently approve or revoke them."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from .auth import Principal, current_forest_principal
from .forest_rbac import role_permits

_AUTH = '''SELECT u.role FROM forest_device_admin_grants p
JOIN forest_asu_set_grants g ON (g.organization_id,g.unit_id,g.set_id,g.user_id)=(p.organization_id,p.unit_id,p.set_id,p.user_id)
JOIN forest_context_grants x ON (x.organization_id,x.unit_id,x.user_id)=(p.organization_id,p.unit_id,p.user_id)
JOIN forest_asu_sets s ON (s.organization_id,s.unit_id,s.id)=(p.organization_id,p.unit_id,p.set_id)
JOIN forest_units f ON (f.organization_id,f.id)=(p.organization_id,p.unit_id)
JOIN organizations o ON o.id=p.organization_id
JOIN users u ON u.id=p.user_id AND u.organization_id=p.organization_id
WHERE p.organization_id=:org AND p.unit_id=:unit AND p.set_id=:set AND p.user_id=:actor AND p.action=:action
AND p.active=true AND g.active=true AND x.active=true AND s.active=true AND f.active=true AND u.active=true AND o.org_type='FOREST_DEPARTMENT' '''
_TARGET = '''SELECT u.role FROM forest_observation_grants a
JOIN forest_asu_set_grants g ON (g.organization_id,g.unit_id,g.user_id)=(a.organization_id,a.unit_id,a.user_id)
JOIN forest_context_grants x ON (x.organization_id,x.unit_id,x.user_id)=(a.organization_id,a.unit_id,a.user_id)
JOIN users u ON u.id=a.user_id AND u.organization_id=a.organization_id
WHERE a.organization_id=:org AND a.unit_id=:unit AND g.set_id=:set AND a.user_id=:operator
AND a.active=true AND g.active=true AND x.active=true AND u.active=true'''
_ACTIONS = {'REGISTER':'device:provision','APPROVE':'device:approve-test','REVOKE':'device:revoke-test'}


class Registration(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    key_id: str = Field(pattern=r'^[a-z0-9-]{1,36}$')
    operator: str = Field(min_length=1, max_length=40)
    device: Literal['camera-01','gas-01','weather-01']
    public_key_hex: str = Field(pattern=r'^[0-9a-f]{64}$')


class Decision(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    digest: str = Field(pattern=r'^[0-9a-f]{64}$')

class DeviceProvisionReceiptResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    key: str
    operator: str
    device: Literal['camera-01','gas-01','weather-01']
    pub: str
    active: bool
    digest: str
    registered_by: str
    registered_at: str
    approved_by: str | None
    approved_at: str | None
    revoked_by: str | None
    revoked_at: str | None
    simulated: Literal[True]
    physical_activation_authorized: Literal[False]


def digest(p):
    return sha256(json.dumps({k:p[k] for k in ('org','unit','set','key','operator','device','pub')},sort_keys=True,separators=(',',':')).encode()).hexdigest()


def make_device_provision_router(engine, *, simulation: bool):
    router = APIRouter(prefix='/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/devices',tags=['virtual-device-provisioning'])

    def authorize(c,p,action,role=None):
        p = {**p,'action':action}
        lock = ' FOR SHARE OF p,g,x,s,f,o,u' if c.dialect.name=='postgresql' else ''
        actual = c.execute(text(_AUTH+lock),p).scalar_one_or_none()
        if not role_permits(actual,_ACTIONS[action]) or (role is not None and actual != role):
            raise HTTPException(404,'Device administration context not found')

    def scope(c,principal,unit,set_id,action):
        if not simulation or not role_permits(principal.role,_ACTIONS[action]):
            raise HTTPException(403,'Synthetic device action not permitted')
        if c.dialect.name=='sqlite': c.exec_driver_sql('BEGIN IMMEDIATE')
        elif c.dialect.name!='postgresql': raise HTTPException(503,'Unsupported database')
        p = dict(org=principal.organization_id,unit=unit,set=set_id,actor=principal.user_id,now=datetime.now(timezone.utc).isoformat())
        authorize(c,p,action,principal.role.value)
        return p

    def target(c,p):
        lock=' FOR SHARE OF a,g,x,u' if c.dialect.name=='postgresql' else ''
        if not role_permits(c.execute(text(_TARGET+lock),p).scalar_one_or_none(),'telemetry:submit'):
            raise HTTPException(404,'Operator scope not found')

    def receipt(row):
        return {**dict(row),'simulated':True,'physical_activation_authorized':False}

    def load(c,p):
        lock=' FOR UPDATE OF k,r' if c.dialect.name=='postgresql' else ''
        row=c.execute(text('''SELECT k.id AS key,k.actor_id AS operator,k.device,k.public_key_hex AS pub,k.active,r.digest,r.registered_by,r.registered_at,r.approved_by,r.approved_at,r.revoked_by,r.revoked_at
            FROM virtual_device_keys k JOIN virtual_device_provision_records r ON r.key_id=k.id
            WHERE k.organization_id=:org AND k.unit_id=:unit AND k.set_id=:set AND k.id=:key'''+lock),p).mappings().one_or_none()
        if row is None: raise HTTPException(404,'Provision record not found')
        if digest({**p,**row}) != row['digest']: raise HTTPException(409,'Device binding changed')
        return row

    @router.post('',status_code=201,response_model=DeviceProvisionReceiptResponse)
    def register(unit_id:str,set_id:str,payload:Registration,principal:Principal=Depends(current_forest_principal)):
        try:
            with engine.begin() as c:
                p=scope(c,principal,unit_id,set_id,'REGISTER')
                p.update(key=payload.key_id,operator=payload.operator,device=payload.device,pub=payload.public_key_hex)
                target(c,p)
                p['digest']=digest(p)
                c.execute(text('''INSERT INTO virtual_device_keys(id,organization_id,unit_id,set_id,actor_id,device,public_key_hex,active)
                    VALUES (:key,:org,:unit,:set,:operator,:device,:pub,false)'''),p)
                c.execute(text('''INSERT INTO virtual_device_provision_records(key_id,digest,registered_by,registered_at)
                    VALUES (:key,:digest,:actor,:now)'''),p)
                return receipt(load(c,p))
        except IntegrityError:
            raise HTTPException(409,'Device identity or slot already registered') from None

    @router.post('/{key_id}/approve-test',response_model=DeviceProvisionReceiptResponse)
    def approve(unit_id:str,set_id:str,key_id:str,payload:Decision,principal:Principal=Depends(current_forest_principal)):
        with engine.begin() as c:
            p=scope(c,principal,unit_id,set_id,'APPROVE'); p['key']=key_id
            row=load(c,p)
            if row['digest']!=payload.digest or row['registered_by']==p['actor'] or row['revoked_by'] is not None or row['approved_by'] is not None or row['active']:
                raise HTTPException(409,'Device approval not permitted')
            authorize(c,{**p,'actor':row['registered_by']},'REGISTER')
            target(c,{**p,'operator':row['operator']})
            c.execute(text('UPDATE virtual_device_keys SET active=true WHERE id=:key'),p)
            c.execute(text('UPDATE virtual_device_provision_records SET approved_by=:actor,approved_at=:now WHERE key_id=:key'),p)
            return receipt(load(c,p))

    @router.post('/{key_id}/revoke-test',response_model=DeviceProvisionReceiptResponse)
    def revoke(unit_id:str,set_id:str,key_id:str,payload:Decision,principal:Principal=Depends(current_forest_principal)):
        with engine.begin() as c:
            p=scope(c,principal,unit_id,set_id,'REVOKE'); p['key']=key_id
            row=load(c,p)
            if row['digest']!=payload.digest or row['revoked_by'] is not None:
                raise HTTPException(409,'Device revocation not permitted')
            c.execute(text('UPDATE virtual_device_keys SET active=false WHERE id=:key'),p)
            c.execute(text('UPDATE virtual_device_provision_records SET revoked_by=:actor,revoked_at=:now WHERE key_id=:key'),p)
            return receipt(load(c,p))
    return router
