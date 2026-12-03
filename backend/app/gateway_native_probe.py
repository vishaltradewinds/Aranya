"""Native gateway acceptance in disposable PostgreSQL 16 only.

Owner-backed API proves lifecycle and locking; separate direct read-only login
proves narrowly scoped visibility. Not production runtime write mediation.
Run after existing numeric and observation probes.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from secrets import token_hex
import json
from sqlalchemy import create_engine,text
from sqlalchemy.pool import NullPool
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import FastAPI
from fastapi.testclient import TestClient
from .auth import Principal,Role,issue_token
from .gateway_diagnostics import make_gateway_router,binding_digest
from .edge_oem_capture import capture
from .signed_oem_diagnostics import sign_capture
from .oem_interoperability import PROFILES
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .schema_readiness import check_database,check_runtime_role
from .restricted_numeric_probe import ORG as OTHER_ORG,UNIT as OTHER_UNIT,ACTOR as OTHER_ACTOR,SET as OTHER_SET,DECOY

ORG,UNIT,SET,ACTOR='synthetic-lab','synthetic-beat','asu-01','field'
KEY,GATEWAY='gateway-native-key','gateway-native'
LOGIN='aranya_gateway_receipt_reader'
BASE=f'/api/v1/forest/units/{UNIT}/asu-sets/{SET}/gateway-keys'
PATH=BASE+'/'+KEY+'/diagnostics'
SCOPE=dict(organization_id=ORG,unit_id=UNIT,set_id=SET)
IDENT=dict(actor_id=ACTOR,gateway_id=GATEWAY,key_id=KEY)

def headers(user,role):
    return {'Authorization':'Bearer '+issue_token(Principal(user,ORG,role),expires_minutes=10)}

def packet(private,sequence,profiles=None):
    record=capture(**SCOPE,run='gateway-native',sequence=sequence,
        profiles=list(PROFILES) if profiles is None else profiles)
    return sign_capture(record,**SCOPE,**IDENT,private_key=private)

def run(owner):
    private=Ed25519PrivateKey.generate()
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM public.forest_gateway_keys')==0,'Unexpected gateway inventory')
        require(scalar(c,'SELECT count(*) FROM public.forest_gateway_diagnostic_receipts')==0,'Unexpected diagnostic receipts')
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{'r':LOGIN})==0,'Reader exists')
        before=(scalar(c,'SELECT count(*) FROM public.virtual_signed_events'),
                scalar(c,'SELECT count(*) FROM public.wildfire_observations'))
        for user,action in (('it','REGISTER'),('it','REVOKE'),('reviewer','APPROVE'),(ACTOR,'SUBMIT')):
            c.execute(text('INSERT INTO public.forest_gateway_grants VALUES (:org,:unit,:set,:user,:action,true)'),
                dict(org=ORG,unit=UNIT,set=SET,user=user,action=action))
    app=FastAPI();app.include_router(make_gateway_router(owner,simulation=True))
    it=headers('it',Role.FOREST_IT);supervisor=headers('reviewer',Role.FOREST_SUPERVISOR);field=headers(ACTOR,Role.FOREST_FIELD)
    first=packet(private,1)
    with TestClient(app) as client:
        r=client.post(BASE,headers=it,json=dict(key_id=KEY,operator_id=ACTOR,gateway_id=GATEWAY,
            public_key_hex=private.public_key().public_bytes_raw().hex()))
        require(r.status_code==201 and r.json()['test_approved'] is False,'Gateway register failed')
        binding=r.json()['binding_sha256'];decision={'binding_sha256':binding}
        require(client.post(PATH,headers=field,json=first).status_code==401,'Pending credential accepted')
        require(client.post(BASE+'/'+KEY+'/approve-test',headers=it,json=decision).status_code==403,'Registrar self approval')
        require(client.post(BASE+'/'+KEY+'/approve-test',headers=supervisor,json=decision).status_code==200,'Independent approval failed')
        r=client.post(PATH,headers=field,json=first)
        require(r.status_code==201 and r.json()['status']=='DIAGNOSTIC_FIXTURE_ONLY' and r.json()['observation_id'] is None,'Receipt failed')
        require(client.post(PATH,headers=field,json=first).json()==r.json(),'Replay receipt differs')
        require(client.post(PATH,headers=field,json=packet(private,1,[next(iter(PROFILES))])).status_code==409,'Conflict accepted')
        require(client.post(PATH,headers=field,json=packet(Ed25519PrivateKey.generate(),2)).status_code==401,'Wrong key accepted')
    second=packet(private,2)
    barrier=Barrier(2,timeout=10)
    def submit():
        with TestClient(app) as client:
            barrier.wait()
            r=client.post(PATH,headers=field,json=second)
            return r.status_code,r.json()
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures=[executor.submit(submit) for _ in range(2)]
        results=[f.result(timeout=30) for f in futures]
    require(sorted(x[0] for x in results)==[200,201] and results[0][1]==results[1][1],'Concurrent receipt replay failed')
    with owner.begin() as holder:
        require(scalar(holder,'SELECT approved_by IS NOT NULL FROM public.forest_gateway_keys WHERE key_id=:k FOR SHARE',{'k':KEY}),'Missing credential lock')
        with owner.begin() as contender:
            identity(contender)
            contender.exec_driver_sql("SET LOCAL lock_timeout='500ms'")
            expect_sqlstate(contender,f"UPDATE public.forest_gateway_keys SET revoked_by='it',revoked_at='time' WHERE key_id='{KEY}'",'55P03')
    with TestClient(app) as client:
        require(client.post(BASE+'/'+KEY+'/revoke-test',headers=it,json=decision).status_code==200,'Revocation failed')
        for body in (first,packet(private,3)):
            require(client.post(PATH,headers=field,json=body).status_code==401,'Revoked credential accepted')
        require(client.post(BASE+'/'+KEY+'/approve-test',headers=supervisor,json=decision).status_code==409,'Revoked key reapproved')
    password=token_hex(24)
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM public.forest_gateway_diagnostic_receipts')==2,'Unexpected receipt count')
        require((scalar(c,'SELECT count(*) FROM public.virtual_signed_events'),scalar(c,'SELECT count(*) FROM public.wildfire_observations'))==before,'Gateway created operational evidence')
        for sql in ("UPDATE public.forest_gateway_keys SET revoked_by=NULL,revoked_at=NULL",
                    "DELETE FROM public.forest_gateway_diagnostic_receipts",
                    "UPDATE public.forest_gateway_diagnostic_receipts SET payload_sha256=capture_sha256",
                    "TRUNCATE public.forest_gateway_diagnostic_receipts"):
            expect_sqlstate(c,sql,'23514')
        # Genuine signed decoy fixtures in another tenant and another set,
        # inserted by the disposable owner, not evidence of decoy API admission.
        for set_id,key_id in ((OTHER_SET,'gateway-other-tenant'),(DECOY,'gateway-other-set')):
            k=Ed25519PrivateKey.generate()
            row=dict(key_id=key_id,organization_id=OTHER_ORG,unit_id=OTHER_UNIT,set_id=set_id,
                operator_id=OTHER_ACTOR,gateway_id='decoy-gateway',public_key_hex=k.public_key().public_bytes_raw().hex())
            c.execute(text("""INSERT INTO public.forest_gateway_keys
                (key_id,organization_id,unit_id,set_id,operator_id,gateway_id,public_key_hex,binding_sha256,registered_by,registered_at)
                VALUES (:key_id,:organization_id,:unit_id,:set_id,:operator_id,:gateway_id,:public_key_hex,:digest,'numeric-it','time')"""),{**row,'digest':binding_digest(row)})
            cap=capture(organization_id=OTHER_ORG,unit_id=OTHER_UNIT,set_id=set_id,run='decoy',sequence=1,profiles=[next(iter(PROFILES))])
            signed=sign_capture(cap,organization_id=OTHER_ORG,unit_id=OTHER_UNIT,set_id=set_id,
                actor_id=OTHER_ACTOR,gateway_id='decoy-gateway',key_id=key_id,private_key=k)
            from hashlib import sha256
            c.execute(text("""INSERT INTO public.forest_gateway_diagnostic_receipts VALUES
                (:key,'decoy',1,:raw,:sig,:digest,:capture,'time')"""),dict(key=key_id,raw=signed['payload_hex'],
                sig=signed['signature_hex'],digest=sha256(bytes.fromhex(signed['payload_hex'])).hexdigest(),capture=cap['capture_sha256']))
        # One same-tenant decoy set/key using existing operator and new set grant.
        c.execute(text("INSERT INTO public.forest_asu_sets VALUES (:org,:unit,'gateway-decoy','Gateway decoy',true)"),dict(org=ORG,unit=UNIT))
        c.execute(text("INSERT INTO public.forest_asu_set_grants VALUES (:org,:unit,'gateway-decoy',:actor,true)"),dict(org=ORG,unit=UNIT,actor=ACTOR))
        k=Ed25519PrivateKey.generate()
        row=dict(key_id='gateway-same-tenant-decoy',organization_id=ORG,unit_id=UNIT,set_id='gateway-decoy',
            operator_id=ACTOR,gateway_id='decoy-gateway',public_key_hex=k.public_key().public_bytes_raw().hex())
        c.execute(text("""INSERT INTO public.forest_gateway_keys
            (key_id,organization_id,unit_id,set_id,operator_id,gateway_id,public_key_hex,binding_sha256,registered_by,registered_at)
            VALUES (:key_id,:organization_id,:unit_id,:set_id,:operator_id,:gateway_id,:public_key_hex,:digest,'it','time')"""),{**row,'digest':binding_digest(row)})
        cap=capture(organization_id=ORG,unit_id=UNIT,set_id='gateway-decoy',run='decoy',sequence=1,profiles=[next(iter(PROFILES))])
        signed=sign_capture(cap,organization_id=ORG,unit_id=UNIT,set_id='gateway-decoy',actor_id=ACTOR,gateway_id='decoy-gateway',key_id=row['key_id'],private_key=k)
        from hashlib import sha256
        c.execute(text("""INSERT INTO public.forest_gateway_diagnostic_receipts VALUES
            (:key,'decoy',1,:raw,:sig,:digest,:capture,'time')"""),dict(key=row['key_id'],raw=signed['payload_hex'],
            sig=signed['signature_hex'],digest=sha256(bytes.fromhex(signed['payload_hex'])).hexdigest(),capture=cap['capture_sha256']))
        require(scalar(c,'SELECT count(*) FROM public.forest_gateway_diagnostic_receipts')==5,'Decoy evidence missing')
        c.exec_driver_sql(f"CREATE ROLE {LOGIN} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.exec_driver_sql(f'GRANT CONNECT ON DATABASE aranya_lab TO {LOGIN}')
        c.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {LOGIN}')
        for table,predicate in [('forest_gateway_keys',f"organization_id='{ORG}' AND unit_id='{UNIT}' AND set_id='{SET}' AND operator_id='{ACTOR}'"),
            ('forest_gateway_diagnostic_receipts',"EXISTS (SELECT 1 FROM public.forest_gateway_keys k WHERE k.key_id=forest_gateway_diagnostic_receipts.key_id)")]:
            require(scalar(c,'SELECT NOT relrowsecurity FROM pg_class WHERE oid=to_regclass(:t)',{'t':'public.'+table}),'Unexpected gateway RLS')
            c.exec_driver_sql(f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY')
            c.exec_driver_sql(f'GRANT SELECT ON public.{table} TO {LOGIN}')
            c.exec_driver_sql(f'CREATE POLICY gateway_reader ON public.{table} FOR SELECT TO {LOGIN} USING ({predicate})')
    reader=create_engine(owner.url.set(username=LOGIN,password=password),poolclass=NullPool,hide_parameters=True)
    try:
        with reader.begin() as c:
            check_runtime_role(c)
            require(scalar(c,'SELECT key_id FROM public.forest_gateway_keys')==KEY,'Gateway scope leak')
            require(scalar(c,'SELECT count(*) FROM public.forest_gateway_diagnostic_receipts')==2,'Receipt scope leak')
            for sql in ('UPDATE public.forest_gateway_keys SET revoked_at=NULL WHERE false',
                'INSERT INTO public.forest_gateway_diagnostic_receipts SELECT * FROM public.forest_gateway_diagnostic_receipts WHERE false',
                'DELETE FROM public.forest_gateway_diagnostic_receipts WHERE false',
                'TRUNCATE public.forest_gateway_diagnostic_receipts','SELECT * FROM public.virtual_signed_events',
                'SET ROLE aranya_lab','ALTER TABLE public.forest_gateway_keys DISABLE ROW LEVEL SECURITY'):
                expect_sqlstate(c,sql,'42501')
    finally:
        reader.dispose()
    return {'native_gateway_lifecycle':True,'concurrent_replay':True,'revocation_lock':True,
        'restricted_gateway_read':True,'restricted_gateway_write':False,'synthetic':True,'production_roles_changed':False}

def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test' and engine.dialect.name=='postgresql','Disposable native lab required')
    check_database(engine,managed=True)
    try:
        result=run(engine)
    except Exception as exc:
        from traceback import extract_tb
        print(json.dumps({'error_type':type(exc).__name__,'frames':[(x.name,x.lineno) for x in extract_tb(exc.__traceback__) if '/app/' in x.filename]}))
        raise RuntimeError('Gateway native acceptance failed') from None
    print(json.dumps(result,sort_keys=True))

if __name__=='__main__':main()
