"""One-shot synthetic acceptance, never a production bootstrap or public endpoint."""
from datetime import datetime, timezone
from contextlib import nullcontext
import argparse
import json
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError
from sqlalchemy import text
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .auth import Principal, Role, issue_token
from .virtual_edge import DEVICES, DeviceKey
from .edge_outbox import Outbox
from .register_adapter import RegisterSource

ORG, UNIT, SET = 'synthetic-lab', 'synthetic-beat', 'asu-01'
USERS = {'field':Role.FOREST_FIELD, 'it':Role.FOREST_IT, 'reviewer':Role.FOREST_SUPERVISOR}
BASE = f'/api/v1/forest/units/{UNIT}'
DEV = f'{BASE}/asu-sets/{SET}/devices'
WILD = f'/api/v1/wildfire/units/{UNIT}'


def seed_empty(c):
    """Internal fixture insertion. Caller must enforce disposable runtime and transaction."""
    if any(c.execute(text(f'SELECT 1 FROM {table} LIMIT 1')).first() for table in ('organizations','users','forest_units','forest_asu_sets','virtual_device_keys','wildfire_observations')):
        raise RuntimeError('Lab seed requires an empty identity and evidence store')
    p=dict(org=ORG,unit=UNIT,set=SET,now=datetime.now(timezone.utc))
    c.execute(text("INSERT INTO organizations(id,name,org_type,created_at) VALUES (:org,'Synthetic acceptance organization','FOREST_DEPARTMENT',:now)"),p)
    c.execute(text("INSERT INTO forest_units(organization_id,id,name,kind,active) VALUES (:org,:unit,'Synthetic beat','BEAT',true)"),p)
    c.execute(text("INSERT INTO forest_asu_sets(organization_id,unit_id,id,label,active) VALUES (:org,:unit,:set,'Synthetic ASU-01',true)"),p)
    for user,role in USERS.items():
        q={**p,'user':user,'role':role.value}
        c.execute(text('INSERT INTO users(id,organization_id,name,role,active,created_at) VALUES (:user,:org,:user,:role,true,:now)'),q)
        c.execute(text('INSERT INTO forest_context_grants VALUES (:org,:unit,:user,true)'),q)
        c.execute(text('INSERT INTO forest_asu_set_grants VALUES (:org,:unit,:set,:user,true)'),q)
    for table,user in (('forest_observation_grants','field'),('forest_dossier_grants','field'),('forest_review_grants','reviewer'),('forest_dossier_review_grants','reviewer'),('forest_spatial_grants','reviewer')):
        c.execute(text(f'INSERT INTO {table} VALUES (:org,:unit,:user,true)'),{**p,'user':user})
    for user,action in (('it','REGISTER'),('reviewer','APPROVE'),('it','REVOKE')):
        c.execute(text('INSERT INTO forest_device_admin_grants VALUES (:org,:unit,:set,:user,:action,true)'),{**p,'user':user,'action':action})
    c.execute(text('INSERT INTO forest_synthetic_envelopes VALUES (:org,:unit,0,0,100,100,true)'),p)
    c.execute(text('INSERT INTO forest_synthetic_set_points VALUES (:org,:unit,:set,25,60,true)'),p)


def require(result, message):
    if not result: raise RuntimeError(message)


def demonstrate(request, transport=None):
    """Exercise the normal API with separate lab identities; never print credentials."""
    def call(user,path,body=None,status=200):
        code, data=request(user,path,body)
        require(code==status and isinstance(data,dict),'Unexpected lab API response')
        return data
    require(call('field',BASE+'/context')['id']==UNIT,'Wrong jurisdiction')
    keys={d:DeviceKey('lab-'+d,Ed25519PrivateKey.generate()) for d in DEVICES}
    for device,key in sorted(keys.items()):
        record=call('it',DEV,dict(key_id=key.key_id,operator='field',device=device,public_key_hex=key.private_key.public_key().public_bytes_raw().hex()),201)
        require(record['active'] == False and record['physical_activation_authorized'] is False,'Unexpected registration authority')
        require(request('field',DEV+'/'+key.key_id+'/approve-test',{'digest':record['digest']})[0]==403,'Field approval not denied')
        approved=call('reviewer',DEV+'/'+key.key_id+'/approve-test',{'digest':record['digest']})
        require(approved['active'] == True and approved['physical_activation_authorized'] is False,'Unexpected approval authority')
    direct = lambda path,packet: request('field',path,packet)
    with (nullcontext(direct) if transport is None else transport(keys,request)) as send, TemporaryDirectory(prefix='aranya-synthetic-') as temp:
        q=Outbox(Path(temp)/'queue.sqlite',organization=ORG,unit=UNIT,actor='field',set_id=SET)
        q.stage(run='acceptance',keys=keys)
        q.stage(run='acceptance',keys=keys,source=RegisterSource(profile='SYNTHETIC-WX-1',registers=[65524,450,123,12],run='acceptance',sequence=6,observed_at=datetime(2026,1,1,tzinfo=timezone.utc),quality='SUSPECT'))
        require(q.status()['pending']==6,'Unexpected staged count')
        require(q.drain(send)['delivered']==6 and q.status()['pending']==0,'Delivery incomplete')
        q.stage(run='acceptance',keys=keys)
        def replay(path,packet):
            result=send(path,packet);require(result[0]==200,'Replay not idempotent');return result
        require(q.drain(replay)['delivered']==5,'Replay incomplete')
    path=f'{BASE}/asu-sets/{SET}/spatial-assessment?run=acceptance'
    before=call('reviewer',path)
    require(before['receipt_count']==6 and before['measurement_count']==4 and before['pending_independent_reviews']==3 and before['confidence'] is None and before['operational_incident'] is False,'Unexpected assessment')
    require(before['advisory']['consistency']=='PASSED','Advisory check failed')
    for row in before['evidence']:
        o=row['observation']
        if o:
            review=call('reviewer',WILD+'/observations/'+o['observation_id']+'/review',dict(decision='DISMISSED',reason='Synthetic acceptance only',source_digest=o['source_digest']),201)
            require(review['operational_incident'] is False,'Unexpected review authority')
    after=call('reviewer',path)
    require(after['pending_independent_reviews']==0 and after['receipt_count']==6 and after['operational_incident'] is False,'Review reconciliation failed')
    return {'synthetic':True,'devices':3,'receipts':6,'replayed':5,'measurements':4,'reviews':3,'physical_activation_authorized':False}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None


def main():
    parser=argparse.ArgumentParser(description="Disposable synthetic acceptance")
    parser.add_argument("--mqtt",action="store_true")
    args=parser.parse_args()
    from .db import engine, RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.environment=='test' and RUNTIME.simulation and engine.dialect.name=='postgresql','Disposable integrated lab required')
    check_database(engine,managed=True)
    with engine.begin() as c:
        require(tuple(c.execute(text('SELECT current_database(),current_user')).one())==('aranya_lab','aranya_lab'),'Wrong database identity')
        c.execute(text('SELECT pg_advisory_xact_lock(71420261203)'))
        seed_empty(c)
    tokens={user:issue_token(Principal(user,ORG,role),expires_minutes=10) for user,role in USERS.items()}
    opener=build_opener(ProxyHandler({}),NoRedirect())
    def request(user,path,body=None):
        req=Request('http://127.0.0.1:8000'+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+tokens[user],'Content-Type':'application/json'})
        try:
            with opener.open(req,timeout=10) as r: return r.status,json.loads(r.read(524288))
        except HTTPError as e:
            e.close();return e.code,None
    transport=None
    if args.mqtt:
        from .mqtt_acceptance import broker_transport
        transport=broker_transport
    print(json.dumps(demonstrate(request,transport=transport),sort_keys=True))


if __name__=='__main__': main()
