"""Disposable ASU-bound numeric telemetry acceptance; not a production writer."""
from datetime import datetime, timezone
from secrets import token_hex
import json
from hashlib import sha256
from sqlalchemy import create_engine, text
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .db_security_probe import identity, require, scalar, expect_sqlstate
from .schema_readiness import check_database, check_runtime_role
from .device_provisioning import digest
from .register_adapter import RegisterSource
from .virtual_signed_intake import SET_DOMAIN, SetSignedPayload, make_signed_router

LOGIN='aranya_numeric_probe'
ORG='synthetic-numeric-probe'
UNIT='numeric-beat'
ACTOR='numeric-field'
SET='numeric-asu'
DECOY='numeric-decoy'
KEY='numeric-weather'
OTHER_KEY='numeric-other-weather'


def policies():
    scope=f"organization_id='{ORG}' AND unit_id='{UNIT}'"
    own=scope+f" AND user_id='{ACTOR}'"
    key_scope=scope+f" AND set_id='{SET}' AND actor_id='{ACTOR}' AND id='{KEY}' AND device='weather-01'"
    return {
        'organizations':f"id='{ORG}'",
        'users':f"organization_id='{ORG}' AND id='{ACTOR}'",
        'forest_units':f"organization_id='{ORG}' AND id='{UNIT}'",
        'forest_context_grants':own,
        'forest_observation_grants':own,
        'forest_asu_sets':scope+f" AND id='{SET}'",
        'forest_asu_set_grants':own+f" AND set_id='{SET}'",
        'virtual_device_keys':key_scope,
        'virtual_device_provision_records':f"key_id='{KEY}'",
    }


def numeric_receipt_predicate():
    """PostgreSQL structural/digest checks, not Ed25519 verification.

    Nested CASE ensures decoding occurs only after bounded hex validation.
    Invalid UTF-8/JSON also fails closed through a database error.
    """
    doc = "(pg_catalog.convert_from(pg_catalog.decode(payload_hex,'hex'),'UTF8')::jsonb)"
    return f"""CASE WHEN length(payload_hex) BETWEEN 2 AND 4096
        AND length(payload_hex)%2=0 AND payload_hex ~ '^[0-9a-f]+
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:role',{'role':LOGIN})==0,'Probe role exists')
        p=dict(org=ORG,unit=UNIT,actor=ACTOR)
        c.execute(text("INSERT INTO public.organizations(id,name,org_type,created_at) VALUES (:org,'Synthetic numeric probe','FOREST_DEPARTMENT',now())"),p)
        c.execute(text("INSERT INTO public.forest_units(organization_id,id,name,kind,active) VALUES (:org,:unit,'Synthetic numeric beat','BEAT',true)"),p)
        for user,role in ((ACTOR,'FOREST_FIELD'),('numeric-it','FOREST_IT'),('numeric-reviewer','FOREST_SUPERVISOR')):
            c.execute(text('INSERT INTO public.users(id,organization_id,name,role,active,created_at) VALUES (:user,:org,:user,:role,true,now())'),{**p,'user':user,'role':role})
        for table in ('forest_context_grants','forest_observation_grants'):
            c.execute(text(f'INSERT INTO public.{table}(organization_id,unit_id,user_id,active) VALUES (:org,:unit,:actor,true)'),p)
        for set_id,key in ((SET,KEY),(DECOY,OTHER_KEY)):
            q={**p,'set':set_id,'key':key,'operator':ACTOR,'device':'weather-01',
               'pub':keys[key].public_key().public_bytes_raw().hex()}
            c.execute(text("INSERT INTO public.forest_asu_sets(organization_id,unit_id,id,label,active) VALUES (:org,:unit,:set,'Numeric fixture',true)"),q)
            c.execute(text('INSERT INTO public.forest_asu_set_grants(organization_id,unit_id,set_id,user_id,active) VALUES (:org,:unit,:set,:actor,true)'),q)
            c.execute(text("""INSERT INTO public.virtual_device_keys(id,organization_id,unit_id,set_id,actor_id,device,public_key_hex,active)
                VALUES (:key,:org,:unit,:set,:actor,:device,:pub,true)"""),q)
            c.execute(text("""INSERT INTO public.virtual_device_provision_records(key_id,digest,registered_by,registered_at,approved_by,approved_at)
                VALUES (:key,:digest,'numeric-it','time','numeric-reviewer','time')"""),{**q,'digest':digest(q)})
        c.exec_driver_sql(f"CREATE ROLE {LOGIN} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.exec_driver_sql(f'GRANT CONNECT ON DATABASE aranya_lab TO {LOGIN}')
        c.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {LOGIN}')
        for table,pred in policies().items():
            c.exec_driver_sql(f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY')
            # Existing dossier lab has added the marker on shared authority tables.
            # New marker is false-only and is not an authorization field.
            if not scalar(c,"SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name=:table AND column_name='probe_lock_marker')",{'table':table}):
                c.exec_driver_sql(f'ALTER TABLE public.{table} ADD COLUMN probe_lock_marker boolean NOT NULL DEFAULT false CHECK (probe_lock_marker=false)')
            c.exec_driver_sql(f'GRANT SELECT, UPDATE (probe_lock_marker) ON public.{table} TO {LOGIN}')
            c.exec_driver_sql(f'CREATE POLICY {LOGIN}_read ON public.{table} FOR SELECT TO {LOGIN} USING ({pred})')
            c.exec_driver_sql(f'CREATE POLICY {LOGIN}_lock ON public.{table} FOR UPDATE TO {LOGIN} USING ({pred}) WITH CHECK ({pred})')
        pred=f"""key_id='{KEY}' AND EXISTS (
            SELECT 1 FROM public.virtual_device_keys k
            JOIN public.virtual_device_provision_records r ON r.key_id=k.id
            JOIN public.forest_asu_sets s ON (s.organization_id,s.unit_id,s.id)=(k.organization_id,k.unit_id,k.set_id)
            JOIN public.forest_asu_set_grants g ON (g.organization_id,g.unit_id,g.set_id,g.user_id)=(k.organization_id,k.unit_id,k.set_id,k.actor_id)
            JOIN public.forest_observation_grants a ON (a.organization_id,a.unit_id,a.user_id)=(k.organization_id,k.unit_id,k.actor_id)
            JOIN public.forest_context_grants x ON (x.organization_id,x.unit_id,x.user_id)=(k.organization_id,k.unit_id,k.actor_id)
            JOIN public.forest_units f ON (f.organization_id,f.id)=(k.organization_id,k.unit_id)
            JOIN public.organizations o ON o.id=k.organization_id
            JOIN public.users u ON u.id=k.actor_id AND u.organization_id=k.organization_id
            WHERE k.id=virtual_signed_events.key_id AND k.active AND s.active AND g.active AND a.active AND x.active AND f.active AND u.active
            AND u.role='FOREST_FIELD' AND o.org_type='FOREST_DEPARTMENT'
            AND r.approved_by IS NOT NULL AND r.approved_at IS NOT NULL AND r.approved_by<>r.registered_by
            AND r.revoked_by IS NULL AND r.revoked_at IS NULL)"""
        c.exec_driver_sql('ALTER TABLE public.virtual_signed_events ENABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'GRANT SELECT, INSERT ON public.virtual_signed_events TO {LOGIN}')
        c.exec_driver_sql(f"CREATE POLICY {LOGIN}_read ON public.virtual_signed_events FOR SELECT TO {LOGIN} USING (key_id='{KEY}')")
        c.exec_driver_sql(f'CREATE POLICY {LOGIN}_insert ON public.virtual_signed_events FOR INSERT TO {LOGIN} WITH CHECK ({pred} AND observation_id IS NULL AND ({numeric_receipt_predicate()}))')


def packet(key, set_id, private, seq):
    frame=RegisterSource(profile='SYNTHETIC-WX-1',registers=[65524,450,123,12],
        run='numeric-proof',sequence=seq,observed_at=datetime(2026,1,1,tzinfo=timezone.utc),
        quality='SUSPECT',include_source=True).read('numeric-proof')[0]
    raw=SetSignedPayload(organization_id=ORG,unit_id=UNIT,actor_id=ACTOR,key_id=key,set_id=set_id,frame=frame).canonical()
    return {'payload_hex':raw.hex(),'signature_hex':private.sign(SET_DOMAIN+raw).hex()},sha256(raw).hexdigest()


def prove_insert_boundary(c, private):
    """Negative direct writes and rolled-back proof that digest is not signature."""
    from cryptography.exceptions import InvalidSignature
    from .measurement_monitor import project
    from sqlalchemy.exc import DBAPIError
    data, checksum = packet(KEY, SET, private, 2)
    params = dict(key=KEY, run='numeric-proof', seq=2, payload=data['payload_hex'],
                  sig=data['signature_hex'], digest=checksum,
                  received=datetime.now(timezone.utc).isoformat())
    insert = text("""INSERT INTO public.virtual_signed_events
        (key_id,run,sequence,payload_hex,signature_hex,payload_sha256,received_at)
        VALUES (:key,:run,:seq,:payload,:sig,:digest,:received)""")
    for altered in ({'digest':'b'*64}, {'seq':3}, {'run':'wrong-run'},
                    {'payload':'xyz'}, {'sig':'00'}, {'received':None}):
        savepoint=c.begin_nested()
        try:
            c.execute(insert,{**params,**altered})
        except DBAPIError as exc:
            savepoint.rollback()
            require(getattr(exc.orig,'sqlstate',None)=='42501','Unexpected structural rejection')
        else:
            savepoint.rollback()
            raise RuntimeError('Malformed numeric receipt accepted')
    savepoint=c.begin_nested()
    try:
        # Demonstrate residual risk explicitly: shape, scope and digest can
        # all be correct without a valid signature. Never persist this row.
        require(c.execute(insert,{**params,'sig':'0'*128}).rowcount==1,
                'Expected digest-only SQL boundary')
        row=c.execute(text("""SELECT sequence,payload_hex,signature_hex,payload_sha256,
            received_at,observation_id FROM public.virtual_signed_events
            WHERE key_id=:key AND run=:run AND sequence=:seq"""),params).mappings().one()
        binding={'operator':ACTOR,'device':'weather-01','pub':private.public_key().public_bytes_raw().hex()}
        try:
            project(row,binding,dict(org=ORG,unit=UNIT,set=SET,key=KEY,run='numeric-proof'))
        except InvalidSignature:
            pass
        else:
            raise RuntimeError('Read-side verification accepted forged signature')
    finally:
        savepoint.rollback()
    require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events')==1,
            'Forged proof persisted')
    return 9


def run(owner):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from .auth import Principal,Role,issue_token
    keys={key:Ed25519PrivateKey.generate() for key in (KEY,OTHER_KEY)}
    password=token_hex(24)
    install(owner,password,keys)
    db=create_engine(owner.url.set(username=LOGIN,password=password),hide_parameters=True)
    try:
        app=FastAPI()
        app.include_router(make_signed_router(db,simulation=True))
        headers={'Authorization':'Bearer '+issue_token(Principal(ACTOR,ORG,Role.FOREST_FIELD),expires_minutes=5)}
        path=f'/api/v1/virtual-lab/units/{UNIT}/telemetry'
        body,digest=packet(KEY,SET,keys[KEY],1)
        other,_=packet(OTHER_KEY,DECOY,keys[OTHER_KEY],1)
        with TestClient(app) as client:
            first=client.post(path,json=body,headers=headers)
            require(first.status_code==201 and first.json()['payload_sha256']==digest and first.json()['observation_id'] is None,'Numeric intake rejected')
            require(client.post(path,json=body,headers=headers).status_code==200,'Numeric replay rejected')
            require(client.post(path,json=other,headers=headers).status_code==401,'Other set accepted')
            bad={**body,'signature_hex':'0'*128}
            require(client.post(path,json=bad,headers=headers).status_code==401,'Invalid signature accepted')
            with db.begin() as c:
                check_runtime_role(c)
                require(scalar(c,'SELECT id FROM public.virtual_device_keys')==KEY,'Device boundary leak')
                require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events')==1,'Receipt boundary leak')
                expect_sqlstate(c,"INSERT INTO public.virtual_signed_events(key_id,run,sequence,payload_hex,signature_hex,payload_sha256) VALUES ('"+OTHER_KEY+"','direct',1,'00',repeat('a',128),repeat('a',64))",'42501')
                expect_sqlstate(c,'UPDATE public.virtual_device_keys SET active=false WHERE false','42501')
                expect_sqlstate(c,'UPDATE public.forest_asu_set_grants SET active=false WHERE false','42501')
                expect_sqlstate(c,'UPDATE public.virtual_signed_events SET payload_hex=payload_hex WHERE false','42501')
                expect_sqlstate(c,'INSERT INTO public.wildfire_observations SELECT * FROM public.wildfire_observations WHERE false','42501')
                structural_checks=prove_insert_boundary(c,keys[KEY])
            with owner.begin() as c:
                identity(c)
                require(c.execute(text("UPDATE public.forest_asu_set_grants SET active=false WHERE organization_id=:org AND unit_id=:unit AND set_id=:set AND user_id=:actor"),dict(org=ORG,unit=UNIT,set=SET,actor=ACTOR)).rowcount==1,'Grant revocation failed')
            next_body,_=packet(KEY,SET,keys[KEY],2)
            require(client.post(path,json=next_body,headers=headers).status_code==401,'Revoked set accepted')
            with db.begin() as c:
                expect_sqlstate(c,"INSERT INTO public.virtual_signed_events(key_id,run,sequence,payload_hex,signature_hex,payload_sha256) VALUES ('"+KEY+"','direct',1,'00',repeat('a',128),repeat('a',64))",'42501')
        with owner.begin() as c:
            identity(c)
            require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events WHERE key_id=:key',{'key':KEY})==1,'Unexpected receipt count')
            require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events WHERE key_id=:key',{'key':OTHER_KEY})==0,'Decoy receipt created')
        return {'native_numeric_checks':15,'structural_boundary_checks':structural_checks,'synthetic':True,'direct_sql_signature_verification':False,'production_role_installed':False}
    finally:
        db.dispose()


def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.environment=='test' and RUNTIME.simulation and engine.dialect.name=='postgresql','Disposable lab required')
    check_database(engine,managed=True)
    try:
        result=run(engine)
    except Exception:
        raise RuntimeError('Disposable numeric telemetry acceptance failed') from None
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':main()

        AND signature_hex ~ '^[0-9a-f]{{128}}
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:role',{'role':LOGIN})==0,'Probe role exists')
        p=dict(org=ORG,unit=UNIT,actor=ACTOR)
        c.execute(text("INSERT INTO public.organizations(id,name,org_type,created_at) VALUES (:org,'Synthetic numeric probe','FOREST_DEPARTMENT',now())"),p)
        c.execute(text("INSERT INTO public.forest_units(organization_id,id,name,kind,active) VALUES (:org,:unit,'Synthetic numeric beat','BEAT',true)"),p)
        for user,role in ((ACTOR,'FOREST_FIELD'),('numeric-it','FOREST_IT'),('numeric-reviewer','FOREST_SUPERVISOR')):
            c.execute(text('INSERT INTO public.users(id,organization_id,name,role,active,created_at) VALUES (:user,:org,:user,:role,true,now())'),{**p,'user':user,'role':role})
        for table in ('forest_context_grants','forest_observation_grants'):
            c.execute(text(f'INSERT INTO public.{table}(organization_id,unit_id,user_id,active) VALUES (:org,:unit,:actor,true)'),p)
        for set_id,key in ((SET,KEY),(DECOY,OTHER_KEY)):
            q={**p,'set':set_id,'key':key,'operator':ACTOR,'device':'weather-01',
               'pub':keys[key].public_key().public_bytes_raw().hex()}
            c.execute(text("INSERT INTO public.forest_asu_sets(organization_id,unit_id,id,label,active) VALUES (:org,:unit,:set,'Numeric fixture',true)"),q)
            c.execute(text('INSERT INTO public.forest_asu_set_grants(organization_id,unit_id,set_id,user_id,active) VALUES (:org,:unit,:set,:actor,true)'),q)
            c.execute(text("""INSERT INTO public.virtual_device_keys(id,organization_id,unit_id,set_id,actor_id,device,public_key_hex,active)
                VALUES (:key,:org,:unit,:set,:actor,:device,:pub,true)"""),q)
            c.execute(text("""INSERT INTO public.virtual_device_provision_records(key_id,digest,registered_by,registered_at,approved_by,approved_at)
                VALUES (:key,:digest,'numeric-it','time','numeric-reviewer','time')"""),{**q,'digest':digest(q)})
        c.exec_driver_sql(f"CREATE ROLE {LOGIN} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.exec_driver_sql(f'GRANT CONNECT ON DATABASE aranya_lab TO {LOGIN}')
        c.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {LOGIN}')
        for table,pred in policies().items():
            c.exec_driver_sql(f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY')
            # Existing dossier lab has added the marker on shared authority tables.
            # New marker is false-only and is not an authorization field.
            if not scalar(c,"SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name=:table AND column_name='probe_lock_marker')",{'table':table}):
                c.exec_driver_sql(f'ALTER TABLE public.{table} ADD COLUMN probe_lock_marker boolean NOT NULL DEFAULT false CHECK (probe_lock_marker=false)')
            c.exec_driver_sql(f'GRANT SELECT, UPDATE (probe_lock_marker) ON public.{table} TO {LOGIN}')
            c.exec_driver_sql(f'CREATE POLICY {LOGIN}_read ON public.{table} FOR SELECT TO {LOGIN} USING ({pred})')
            c.exec_driver_sql(f'CREATE POLICY {LOGIN}_lock ON public.{table} FOR UPDATE TO {LOGIN} USING ({pred}) WITH CHECK ({pred})')
        pred=f"""key_id='{KEY}' AND EXISTS (
            SELECT 1 FROM public.virtual_device_keys k
            JOIN public.virtual_device_provision_records r ON r.key_id=k.id
            JOIN public.forest_asu_sets s ON (s.organization_id,s.unit_id,s.id)=(k.organization_id,k.unit_id,k.set_id)
            JOIN public.forest_asu_set_grants g ON (g.organization_id,g.unit_id,g.set_id,g.user_id)=(k.organization_id,k.unit_id,k.set_id,k.actor_id)
            JOIN public.forest_observation_grants a ON (a.organization_id,a.unit_id,a.user_id)=(k.organization_id,k.unit_id,k.actor_id)
            JOIN public.forest_context_grants x ON (x.organization_id,x.unit_id,x.user_id)=(k.organization_id,k.unit_id,k.actor_id)
            JOIN public.forest_units f ON (f.organization_id,f.id)=(k.organization_id,k.unit_id)
            JOIN public.organizations o ON o.id=k.organization_id
            JOIN public.users u ON u.id=k.actor_id AND u.organization_id=k.organization_id
            WHERE k.id=virtual_signed_events.key_id AND k.active AND s.active AND g.active AND a.active AND x.active AND f.active AND u.active
            AND u.role='FOREST_FIELD' AND o.org_type='FOREST_DEPARTMENT'
            AND r.approved_by IS NOT NULL AND r.approved_at IS NOT NULL AND r.approved_by<>r.registered_by
            AND r.revoked_by IS NULL AND r.revoked_at IS NULL)"""
        c.exec_driver_sql('ALTER TABLE public.virtual_signed_events ENABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'GRANT SELECT, INSERT ON public.virtual_signed_events TO {LOGIN}')
        c.exec_driver_sql(f"CREATE POLICY {LOGIN}_read ON public.virtual_signed_events FOR SELECT TO {LOGIN} USING (key_id='{KEY}')")
        c.exec_driver_sql(f'CREATE POLICY {LOGIN}_insert ON public.virtual_signed_events FOR INSERT TO {LOGIN} WITH CHECK ({pred} AND observation_id IS NULL)')


def packet(key, set_id, private, seq):
    frame=RegisterSource(profile='SYNTHETIC-WX-1',registers=[65524,450,123,12],
        run='numeric-proof',sequence=seq,observed_at=datetime(2026,1,1,tzinfo=timezone.utc),
        quality='SUSPECT',include_source=True).read('numeric-proof')[0]
    raw=SetSignedPayload(organization_id=ORG,unit_id=UNIT,actor_id=ACTOR,key_id=key,set_id=set_id,frame=frame).canonical()
    return {'payload_hex':raw.hex(),'signature_hex':private.sign(SET_DOMAIN+raw).hex()},sha256(raw).hexdigest()


def run(owner):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from .auth import Principal,Role,issue_token
    keys={key:Ed25519PrivateKey.generate() for key in (KEY,OTHER_KEY)}
    password=token_hex(24)
    install(owner,password,keys)
    db=create_engine(owner.url.set(username=LOGIN,password=password),hide_parameters=True)
    try:
        app=FastAPI()
        app.include_router(make_signed_router(db,simulation=True))
        headers={'Authorization':'Bearer '+issue_token(Principal(ACTOR,ORG,Role.FOREST_FIELD),expires_minutes=5)}
        path=f'/api/v1/virtual-lab/units/{UNIT}/telemetry'
        body,digest=packet(KEY,SET,keys[KEY],1)
        other,_=packet(OTHER_KEY,DECOY,keys[OTHER_KEY],1)
        with TestClient(app) as client:
            first=client.post(path,json=body,headers=headers)
            require(first.status_code==201 and first.json()['payload_sha256']==digest and first.json()['observation_id'] is None,'Numeric intake rejected')
            require(client.post(path,json=body,headers=headers).status_code==200,'Numeric replay rejected')
            require(client.post(path,json=other,headers=headers).status_code==401,'Other set accepted')
            bad={**body,'signature_hex':'0'*128}
            require(client.post(path,json=bad,headers=headers).status_code==401,'Invalid signature accepted')
            with db.begin() as c:
                check_runtime_role(c)
                require(scalar(c,'SELECT id FROM public.virtual_device_keys')==KEY,'Device boundary leak')
                require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events')==1,'Receipt boundary leak')
                expect_sqlstate(c,"INSERT INTO public.virtual_signed_events(key_id,run,sequence,payload_hex,signature_hex,payload_sha256) VALUES ('"+OTHER_KEY+"','direct',1,'00',repeat('a',128),repeat('a',64))",'42501')
                expect_sqlstate(c,'UPDATE public.virtual_device_keys SET active=false WHERE false','42501')
                expect_sqlstate(c,'UPDATE public.forest_asu_set_grants SET active=false WHERE false','42501')
                expect_sqlstate(c,'UPDATE public.virtual_signed_events SET payload_hex=payload_hex WHERE false','42501')
                expect_sqlstate(c,'INSERT INTO public.wildfire_observations SELECT * FROM public.wildfire_observations WHERE false','42501')
            with owner.begin() as c:
                identity(c)
                require(c.execute(text("UPDATE public.forest_asu_set_grants SET active=false WHERE organization_id=:org AND unit_id=:unit AND set_id=:set AND user_id=:actor"),dict(org=ORG,unit=UNIT,set=SET,actor=ACTOR)).rowcount==1,'Grant revocation failed')
            next_body,_=packet(KEY,SET,keys[KEY],2)
            require(client.post(path,json=next_body,headers=headers).status_code==401,'Revoked set accepted')
            with db.begin() as c:
                expect_sqlstate(c,"INSERT INTO public.virtual_signed_events(key_id,run,sequence,payload_hex,signature_hex,payload_sha256) VALUES ('"+KEY+"','direct',1,'00',repeat('a',128),repeat('a',64))",'42501')
        with owner.begin() as c:
            identity(c)
            require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events WHERE key_id=:key',{'key':KEY})==1,'Unexpected receipt count')
            require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events WHERE key_id=:key',{'key':OTHER_KEY})==0,'Decoy receipt created')
        return {'native_numeric_checks':15,'synthetic':True,'direct_sql_signature_verification':False,'production_role_installed':False}
    finally:
        db.dispose()


def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.environment=='test' and RUNTIME.simulation and engine.dialect.name=='postgresql','Disposable lab required')
    check_database(engine,managed=True)
    try:
        result=run(engine)
    except Exception:
        raise RuntimeError('Disposable numeric telemetry acceptance failed') from None
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':main()

        AND payload_sha256 ~ '^[0-9a-f]{{64}}
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:role',{'role':LOGIN})==0,'Probe role exists')
        p=dict(org=ORG,unit=UNIT,actor=ACTOR)
        c.execute(text("INSERT INTO public.organizations(id,name,org_type,created_at) VALUES (:org,'Synthetic numeric probe','FOREST_DEPARTMENT',now())"),p)
        c.execute(text("INSERT INTO public.forest_units(organization_id,id,name,kind,active) VALUES (:org,:unit,'Synthetic numeric beat','BEAT',true)"),p)
        for user,role in ((ACTOR,'FOREST_FIELD'),('numeric-it','FOREST_IT'),('numeric-reviewer','FOREST_SUPERVISOR')):
            c.execute(text('INSERT INTO public.users(id,organization_id,name,role,active,created_at) VALUES (:user,:org,:user,:role,true,now())'),{**p,'user':user,'role':role})
        for table in ('forest_context_grants','forest_observation_grants'):
            c.execute(text(f'INSERT INTO public.{table}(organization_id,unit_id,user_id,active) VALUES (:org,:unit,:actor,true)'),p)
        for set_id,key in ((SET,KEY),(DECOY,OTHER_KEY)):
            q={**p,'set':set_id,'key':key,'operator':ACTOR,'device':'weather-01',
               'pub':keys[key].public_key().public_bytes_raw().hex()}
            c.execute(text("INSERT INTO public.forest_asu_sets(organization_id,unit_id,id,label,active) VALUES (:org,:unit,:set,'Numeric fixture',true)"),q)
            c.execute(text('INSERT INTO public.forest_asu_set_grants(organization_id,unit_id,set_id,user_id,active) VALUES (:org,:unit,:set,:actor,true)'),q)
            c.execute(text("""INSERT INTO public.virtual_device_keys(id,organization_id,unit_id,set_id,actor_id,device,public_key_hex,active)
                VALUES (:key,:org,:unit,:set,:actor,:device,:pub,true)"""),q)
            c.execute(text("""INSERT INTO public.virtual_device_provision_records(key_id,digest,registered_by,registered_at,approved_by,approved_at)
                VALUES (:key,:digest,'numeric-it','time','numeric-reviewer','time')"""),{**q,'digest':digest(q)})
        c.exec_driver_sql(f"CREATE ROLE {LOGIN} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.exec_driver_sql(f'GRANT CONNECT ON DATABASE aranya_lab TO {LOGIN}')
        c.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {LOGIN}')
        for table,pred in policies().items():
            c.exec_driver_sql(f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY')
            # Existing dossier lab has added the marker on shared authority tables.
            # New marker is false-only and is not an authorization field.
            if not scalar(c,"SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name=:table AND column_name='probe_lock_marker')",{'table':table}):
                c.exec_driver_sql(f'ALTER TABLE public.{table} ADD COLUMN probe_lock_marker boolean NOT NULL DEFAULT false CHECK (probe_lock_marker=false)')
            c.exec_driver_sql(f'GRANT SELECT, UPDATE (probe_lock_marker) ON public.{table} TO {LOGIN}')
            c.exec_driver_sql(f'CREATE POLICY {LOGIN}_read ON public.{table} FOR SELECT TO {LOGIN} USING ({pred})')
            c.exec_driver_sql(f'CREATE POLICY {LOGIN}_lock ON public.{table} FOR UPDATE TO {LOGIN} USING ({pred}) WITH CHECK ({pred})')
        pred=f"""key_id='{KEY}' AND EXISTS (
            SELECT 1 FROM public.virtual_device_keys k
            JOIN public.virtual_device_provision_records r ON r.key_id=k.id
            JOIN public.forest_asu_sets s ON (s.organization_id,s.unit_id,s.id)=(k.organization_id,k.unit_id,k.set_id)
            JOIN public.forest_asu_set_grants g ON (g.organization_id,g.unit_id,g.set_id,g.user_id)=(k.organization_id,k.unit_id,k.set_id,k.actor_id)
            JOIN public.forest_observation_grants a ON (a.organization_id,a.unit_id,a.user_id)=(k.organization_id,k.unit_id,k.actor_id)
            JOIN public.forest_context_grants x ON (x.organization_id,x.unit_id,x.user_id)=(k.organization_id,k.unit_id,k.actor_id)
            JOIN public.forest_units f ON (f.organization_id,f.id)=(k.organization_id,k.unit_id)
            JOIN public.organizations o ON o.id=k.organization_id
            JOIN public.users u ON u.id=k.actor_id AND u.organization_id=k.organization_id
            WHERE k.id=virtual_signed_events.key_id AND k.active AND s.active AND g.active AND a.active AND x.active AND f.active AND u.active
            AND u.role='FOREST_FIELD' AND o.org_type='FOREST_DEPARTMENT'
            AND r.approved_by IS NOT NULL AND r.approved_at IS NOT NULL AND r.approved_by<>r.registered_by
            AND r.revoked_by IS NULL AND r.revoked_at IS NULL)"""
        c.exec_driver_sql('ALTER TABLE public.virtual_signed_events ENABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'GRANT SELECT, INSERT ON public.virtual_signed_events TO {LOGIN}')
        c.exec_driver_sql(f"CREATE POLICY {LOGIN}_read ON public.virtual_signed_events FOR SELECT TO {LOGIN} USING (key_id='{KEY}')")
        c.exec_driver_sql(f'CREATE POLICY {LOGIN}_insert ON public.virtual_signed_events FOR INSERT TO {LOGIN} WITH CHECK ({pred} AND observation_id IS NULL)')


def packet(key, set_id, private, seq):
    frame=RegisterSource(profile='SYNTHETIC-WX-1',registers=[65524,450,123,12],
        run='numeric-proof',sequence=seq,observed_at=datetime(2026,1,1,tzinfo=timezone.utc),
        quality='SUSPECT',include_source=True).read('numeric-proof')[0]
    raw=SetSignedPayload(organization_id=ORG,unit_id=UNIT,actor_id=ACTOR,key_id=key,set_id=set_id,frame=frame).canonical()
    return {'payload_hex':raw.hex(),'signature_hex':private.sign(SET_DOMAIN+raw).hex()},sha256(raw).hexdigest()


def run(owner):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from .auth import Principal,Role,issue_token
    keys={key:Ed25519PrivateKey.generate() for key in (KEY,OTHER_KEY)}
    password=token_hex(24)
    install(owner,password,keys)
    db=create_engine(owner.url.set(username=LOGIN,password=password),hide_parameters=True)
    try:
        app=FastAPI()
        app.include_router(make_signed_router(db,simulation=True))
        headers={'Authorization':'Bearer '+issue_token(Principal(ACTOR,ORG,Role.FOREST_FIELD),expires_minutes=5)}
        path=f'/api/v1/virtual-lab/units/{UNIT}/telemetry'
        body,digest=packet(KEY,SET,keys[KEY],1)
        other,_=packet(OTHER_KEY,DECOY,keys[OTHER_KEY],1)
        with TestClient(app) as client:
            first=client.post(path,json=body,headers=headers)
            require(first.status_code==201 and first.json()['payload_sha256']==digest and first.json()['observation_id'] is None,'Numeric intake rejected')
            require(client.post(path,json=body,headers=headers).status_code==200,'Numeric replay rejected')
            require(client.post(path,json=other,headers=headers).status_code==401,'Other set accepted')
            bad={**body,'signature_hex':'0'*128}
            require(client.post(path,json=bad,headers=headers).status_code==401,'Invalid signature accepted')
            with db.begin() as c:
                check_runtime_role(c)
                require(scalar(c,'SELECT id FROM public.virtual_device_keys')==KEY,'Device boundary leak')
                require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events')==1,'Receipt boundary leak')
                expect_sqlstate(c,"INSERT INTO public.virtual_signed_events(key_id,run,sequence,payload_hex,signature_hex,payload_sha256) VALUES ('"+OTHER_KEY+"','direct',1,'00',repeat('a',128),repeat('a',64))",'42501')
                expect_sqlstate(c,'UPDATE public.virtual_device_keys SET active=false WHERE false','42501')
                expect_sqlstate(c,'UPDATE public.forest_asu_set_grants SET active=false WHERE false','42501')
                expect_sqlstate(c,'UPDATE public.virtual_signed_events SET payload_hex=payload_hex WHERE false','42501')
                expect_sqlstate(c,'INSERT INTO public.wildfire_observations SELECT * FROM public.wildfire_observations WHERE false','42501')
            with owner.begin() as c:
                identity(c)
                require(c.execute(text("UPDATE public.forest_asu_set_grants SET active=false WHERE organization_id=:org AND unit_id=:unit AND set_id=:set AND user_id=:actor"),dict(org=ORG,unit=UNIT,set=SET,actor=ACTOR)).rowcount==1,'Grant revocation failed')
            next_body,_=packet(KEY,SET,keys[KEY],2)
            require(client.post(path,json=next_body,headers=headers).status_code==401,'Revoked set accepted')
            with db.begin() as c:
                expect_sqlstate(c,"INSERT INTO public.virtual_signed_events(key_id,run,sequence,payload_hex,signature_hex,payload_sha256) VALUES ('"+KEY+"','direct',1,'00',repeat('a',128),repeat('a',64))",'42501')
        with owner.begin() as c:
            identity(c)
            require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events WHERE key_id=:key',{'key':KEY})==1,'Unexpected receipt count')
            require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events WHERE key_id=:key',{'key':OTHER_KEY})==0,'Decoy receipt created')
        return {'native_numeric_checks':15,'synthetic':True,'direct_sql_signature_verification':False,'production_role_installed':False}
    finally:
        db.dispose()


def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.environment=='test' and RUNTIME.simulation and engine.dialect.name=='postgresql','Disposable lab required')
    check_database(engine,managed=True)
    try:
        result=run(engine)
    except Exception:
        raise RuntimeError('Disposable numeric telemetry acceptance failed') from None
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':main()

        AND received_at IS NOT NULL
        THEN CASE WHEN pg_catalog.encode(pg_catalog.sha256(pg_catalog.decode(payload_hex,'hex')),'hex')=payload_sha256
        THEN (
            {doc}->>'organization_id'='{ORG}' AND {doc}->>'unit_id'='{UNIT}'
            AND {doc}->>'set_id'='{SET}' AND {doc}->>'actor_id'='{ACTOR}'
            AND {doc}->>'key_id'=key_id
            AND {doc}->'frame'->>'device'='weather-01'
            AND {doc}->'frame'->>'run'=run
            AND {doc}->'frame'->'sequence'=pg_catalog.to_jsonb(sequence)
            AND {doc}->'frame'->'simulated'='true'::jsonb
            AND {doc}->'frame'->>'signal'='NORMAL'
            AND pg_catalog.jsonb_typeof({doc}->'frame'->'measurements')='array'
        ) IS TRUE ELSE false END ELSE false END"""


def install(owner,password,keys):
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:role',{'role':LOGIN})==0,'Probe role exists')
        p=dict(org=ORG,unit=UNIT,actor=ACTOR)
        c.execute(text("INSERT INTO public.organizations(id,name,org_type,created_at) VALUES (:org,'Synthetic numeric probe','FOREST_DEPARTMENT',now())"),p)
        c.execute(text("INSERT INTO public.forest_units(organization_id,id,name,kind,active) VALUES (:org,:unit,'Synthetic numeric beat','BEAT',true)"),p)
        for user,role in ((ACTOR,'FOREST_FIELD'),('numeric-it','FOREST_IT'),('numeric-reviewer','FOREST_SUPERVISOR')):
            c.execute(text('INSERT INTO public.users(id,organization_id,name,role,active,created_at) VALUES (:user,:org,:user,:role,true,now())'),{**p,'user':user,'role':role})
        for table in ('forest_context_grants','forest_observation_grants'):
            c.execute(text(f'INSERT INTO public.{table}(organization_id,unit_id,user_id,active) VALUES (:org,:unit,:actor,true)'),p)
        for set_id,key in ((SET,KEY),(DECOY,OTHER_KEY)):
            q={**p,'set':set_id,'key':key,'operator':ACTOR,'device':'weather-01',
               'pub':keys[key].public_key().public_bytes_raw().hex()}
            c.execute(text("INSERT INTO public.forest_asu_sets(organization_id,unit_id,id,label,active) VALUES (:org,:unit,:set,'Numeric fixture',true)"),q)
            c.execute(text('INSERT INTO public.forest_asu_set_grants(organization_id,unit_id,set_id,user_id,active) VALUES (:org,:unit,:set,:actor,true)'),q)
            c.execute(text("""INSERT INTO public.virtual_device_keys(id,organization_id,unit_id,set_id,actor_id,device,public_key_hex,active)
                VALUES (:key,:org,:unit,:set,:actor,:device,:pub,true)"""),q)
            c.execute(text("""INSERT INTO public.virtual_device_provision_records(key_id,digest,registered_by,registered_at,approved_by,approved_at)
                VALUES (:key,:digest,'numeric-it','time','numeric-reviewer','time')"""),{**q,'digest':digest(q)})
        c.exec_driver_sql(f"CREATE ROLE {LOGIN} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.exec_driver_sql(f'GRANT CONNECT ON DATABASE aranya_lab TO {LOGIN}')
        c.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {LOGIN}')
        for table,pred in policies().items():
            c.exec_driver_sql(f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY')
            # Existing dossier lab has added the marker on shared authority tables.
            # New marker is false-only and is not an authorization field.
            if not scalar(c,"SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name=:table AND column_name='probe_lock_marker')",{'table':table}):
                c.exec_driver_sql(f'ALTER TABLE public.{table} ADD COLUMN probe_lock_marker boolean NOT NULL DEFAULT false CHECK (probe_lock_marker=false)')
            c.exec_driver_sql(f'GRANT SELECT, UPDATE (probe_lock_marker) ON public.{table} TO {LOGIN}')
            c.exec_driver_sql(f'CREATE POLICY {LOGIN}_read ON public.{table} FOR SELECT TO {LOGIN} USING ({pred})')
            c.exec_driver_sql(f'CREATE POLICY {LOGIN}_lock ON public.{table} FOR UPDATE TO {LOGIN} USING ({pred}) WITH CHECK ({pred})')
        pred=f"""key_id='{KEY}' AND EXISTS (
            SELECT 1 FROM public.virtual_device_keys k
            JOIN public.virtual_device_provision_records r ON r.key_id=k.id
            JOIN public.forest_asu_sets s ON (s.organization_id,s.unit_id,s.id)=(k.organization_id,k.unit_id,k.set_id)
            JOIN public.forest_asu_set_grants g ON (g.organization_id,g.unit_id,g.set_id,g.user_id)=(k.organization_id,k.unit_id,k.set_id,k.actor_id)
            JOIN public.forest_observation_grants a ON (a.organization_id,a.unit_id,a.user_id)=(k.organization_id,k.unit_id,k.actor_id)
            JOIN public.forest_context_grants x ON (x.organization_id,x.unit_id,x.user_id)=(k.organization_id,k.unit_id,k.actor_id)
            JOIN public.forest_units f ON (f.organization_id,f.id)=(k.organization_id,k.unit_id)
            JOIN public.organizations o ON o.id=k.organization_id
            JOIN public.users u ON u.id=k.actor_id AND u.organization_id=k.organization_id
            WHERE k.id=virtual_signed_events.key_id AND k.active AND s.active AND g.active AND a.active AND x.active AND f.active AND u.active
            AND u.role='FOREST_FIELD' AND o.org_type='FOREST_DEPARTMENT'
            AND r.approved_by IS NOT NULL AND r.approved_at IS NOT NULL AND r.approved_by<>r.registered_by
            AND r.revoked_by IS NULL AND r.revoked_at IS NULL)"""
        c.exec_driver_sql('ALTER TABLE public.virtual_signed_events ENABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'GRANT SELECT, INSERT ON public.virtual_signed_events TO {LOGIN}')
        c.exec_driver_sql(f"CREATE POLICY {LOGIN}_read ON public.virtual_signed_events FOR SELECT TO {LOGIN} USING (key_id='{KEY}')")
        c.exec_driver_sql(f'CREATE POLICY {LOGIN}_insert ON public.virtual_signed_events FOR INSERT TO {LOGIN} WITH CHECK ({pred} AND observation_id IS NULL)')


def packet(key, set_id, private, seq):
    frame=RegisterSource(profile='SYNTHETIC-WX-1',registers=[65524,450,123,12],
        run='numeric-proof',sequence=seq,observed_at=datetime(2026,1,1,tzinfo=timezone.utc),
        quality='SUSPECT',include_source=True).read('numeric-proof')[0]
    raw=SetSignedPayload(organization_id=ORG,unit_id=UNIT,actor_id=ACTOR,key_id=key,set_id=set_id,frame=frame).canonical()
    return {'payload_hex':raw.hex(),'signature_hex':private.sign(SET_DOMAIN+raw).hex()},sha256(raw).hexdigest()


def run(owner):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from .auth import Principal,Role,issue_token
    keys={key:Ed25519PrivateKey.generate() for key in (KEY,OTHER_KEY)}
    password=token_hex(24)
    install(owner,password,keys)
    db=create_engine(owner.url.set(username=LOGIN,password=password),hide_parameters=True)
    try:
        app=FastAPI()
        app.include_router(make_signed_router(db,simulation=True))
        headers={'Authorization':'Bearer '+issue_token(Principal(ACTOR,ORG,Role.FOREST_FIELD),expires_minutes=5)}
        path=f'/api/v1/virtual-lab/units/{UNIT}/telemetry'
        body,digest=packet(KEY,SET,keys[KEY],1)
        other,_=packet(OTHER_KEY,DECOY,keys[OTHER_KEY],1)
        with TestClient(app) as client:
            first=client.post(path,json=body,headers=headers)
            require(first.status_code==201 and first.json()['payload_sha256']==digest and first.json()['observation_id'] is None,'Numeric intake rejected')
            require(client.post(path,json=body,headers=headers).status_code==200,'Numeric replay rejected')
            require(client.post(path,json=other,headers=headers).status_code==401,'Other set accepted')
            bad={**body,'signature_hex':'0'*128}
            require(client.post(path,json=bad,headers=headers).status_code==401,'Invalid signature accepted')
            with db.begin() as c:
                check_runtime_role(c)
                require(scalar(c,'SELECT id FROM public.virtual_device_keys')==KEY,'Device boundary leak')
                require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events')==1,'Receipt boundary leak')
                expect_sqlstate(c,"INSERT INTO public.virtual_signed_events(key_id,run,sequence,payload_hex,signature_hex,payload_sha256) VALUES ('"+OTHER_KEY+"','direct',1,'00',repeat('a',128),repeat('a',64))",'42501')
                expect_sqlstate(c,'UPDATE public.virtual_device_keys SET active=false WHERE false','42501')
                expect_sqlstate(c,'UPDATE public.forest_asu_set_grants SET active=false WHERE false','42501')
                expect_sqlstate(c,'UPDATE public.virtual_signed_events SET payload_hex=payload_hex WHERE false','42501')
                expect_sqlstate(c,'INSERT INTO public.wildfire_observations SELECT * FROM public.wildfire_observations WHERE false','42501')
            with owner.begin() as c:
                identity(c)
                require(c.execute(text("UPDATE public.forest_asu_set_grants SET active=false WHERE organization_id=:org AND unit_id=:unit AND set_id=:set AND user_id=:actor"),dict(org=ORG,unit=UNIT,set=SET,actor=ACTOR)).rowcount==1,'Grant revocation failed')
            next_body,_=packet(KEY,SET,keys[KEY],2)
            require(client.post(path,json=next_body,headers=headers).status_code==401,'Revoked set accepted')
            with db.begin() as c:
                expect_sqlstate(c,"INSERT INTO public.virtual_signed_events(key_id,run,sequence,payload_hex,signature_hex,payload_sha256) VALUES ('"+KEY+"','direct',1,'00',repeat('a',128),repeat('a',64))",'42501')
        with owner.begin() as c:
            identity(c)
            require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events WHERE key_id=:key',{'key':KEY})==1,'Unexpected receipt count')
            require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events WHERE key_id=:key',{'key':OTHER_KEY})==0,'Decoy receipt created')
        return {'native_numeric_checks':15,'synthetic':True,'direct_sql_signature_verification':False,'production_role_installed':False}
    finally:
        db.dispose()


def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.environment=='test' and RUNTIME.simulation and engine.dialect.name=='postgresql','Disposable lab required')
    check_database(engine,managed=True)
    try:
        result=run(engine)
    except Exception:
        raise RuntimeError('Disposable numeric telemetry acceptance failed') from None
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':main()
