"""Disposable camera evidence lifecycle, after restricted numeric acceptance."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from secrets import token_hex
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from .restricted_numeric_probe import ORG, UNIT, SET, ACTOR, policies, KEY as NUMERIC_KEY
from .db_security_probe import identity, require, scalar, expect_sqlstate
from .schema_readiness import check_database, check_runtime_role
from .device_provisioning import digest
from .virtual_lab import VirtualFrame
from .virtual_signed_intake import SetSignedPayload, SET_DOMAIN, make_signed_router

KEY='observation-camera'
WRITER='aranya_observation_writer'
VERIFIER='aranya_observation_verifier'
TABLE='observation_probe_attestations'
RUN='observation-proof'


def packet(private, sequence):
    frame=VirtualFrame(run=RUN,device='camera-01',sequence=sequence,
        observed_at=datetime(2026,1,1,tzinfo=timezone.utc),signal='SMOKE')
    payload=SetSignedPayload(organization_id=ORG,unit_id=UNIT,actor_id=ACTOR,key_id=KEY,set_id=SET,frame=frame)
    raw=payload.canonical()
    return dict(payload_hex=raw.hex(),signature_hex=private.sign(SET_DOMAIN+raw).hex())


def verified_fields(envelope, public_key):
    raw=bytes.fromhex(envelope['payload_hex'])
    payload=SetSignedPayload.model_validate_json(raw)
    if (raw!=payload.canonical() or
        (payload.organization_id,payload.unit_id,payload.set_id,payload.actor_id,payload.key_id,payload.frame.device,payload.frame.run)
        !=(ORG,UNIT,SET,ACTOR,KEY,'camera-01',RUN)):
        raise ValueError('Observation scope mismatch')
    Ed25519PublicKey.from_public_bytes(public_key).verify(bytes.fromhex(envelope['signature_hex']),SET_DOMAIN+raw)
    obs=payload.frame.observation()
    if obs is None: raise ValueError('Observation required')
    canonical={k:obs[k] for k in ('kind','observed_at','note','simulated')}
    checksum=sha256(json.dumps(canonical,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
    return dict(key=KEY,run=RUN,seq=payload.frame.sequence,raw=raw.hex(),sig=envelope['signature_hex'],
        digest=sha256(raw).hexdigest(),event=f'signed:{KEY}:{RUN}:{payload.frame.sequence}',
        kind=obs['kind'],observed=obs['observed_at'],note=obs['note'],obs_digest=checksum)


def install(owner,passwords,public_key):
    with owner.begin() as c:
        identity(c)
        for role,pw in passwords.items():
            require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:role',{'role':role})==0,'Role exists')
            c.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{pw}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.exec_driver_sql(f'GRANT CONNECT ON DATABASE aranya_lab TO {role}')
            c.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {role}')
        p=dict(org=ORG,unit=UNIT,set=SET,key=KEY,operator=ACTOR,device='camera-01',pub=public_key.hex())
        c.execute(text("""INSERT INTO public.virtual_device_keys(id,organization_id,unit_id,set_id,actor_id,device,public_key_hex,active)
            VALUES (:key,:org,:unit,:set,:operator,:device,:pub,true)"""),p)
        c.execute(text("""INSERT INTO public.virtual_device_provision_records(key_id,digest,registered_by,registered_at,approved_by,approved_at)
            VALUES (:key,:digest,'numeric-it','time','numeric-reviewer','time')"""),{**p,'digest':digest(p)})
        for table,pred in policies().items():
            pred=pred.replace(NUMERIC_KEY,KEY).replace('weather-01','camera-01')
            c.exec_driver_sql(f'GRANT SELECT, UPDATE (probe_lock_marker) ON public.{table} TO {WRITER}')
            c.exec_driver_sql(f'CREATE POLICY {WRITER}_read ON public.{table} FOR SELECT TO {WRITER} USING ({pred})')
            c.exec_driver_sql(f'CREATE POLICY {WRITER}_lock ON public.{table} FOR UPDATE TO {WRITER} USING ({pred}) WITH CHECK ({pred})')
        c.exec_driver_sql(f"""CREATE TABLE public.{TABLE} (
            key_id varchar(36) NOT NULL REFERENCES public.virtual_device_keys(id),
            run varchar(20) NOT NULL, sequence integer NOT NULL,
            payload_hex text NOT NULL, signature_hex varchar(128) NOT NULL, payload_sha256 varchar(64) NOT NULL,
            event_id varchar(80) NOT NULL UNIQUE, kind varchar(20) NOT NULL, observed_at varchar(40) NOT NULL,
            note text NOT NULL, observation_digest varchar(64) NOT NULL,
            PRIMARY KEY(key_id,run,sequence), CHECK(key_id='{KEY}'))""")
        c.exec_driver_sql(f'REVOKE ALL ON public.{TABLE} FROM PUBLIC')
        c.exec_driver_sql(f'GRANT SELECT ON public.{TABLE} TO {WRITER}')
        c.exec_driver_sql(f'GRANT SELECT, INSERT ON public.{TABLE} TO {VERIFIER}')
        exact=f"""key_id='{KEY}' AND EXISTS (SELECT 1 FROM public.{TABLE} a
            WHERE (a.key_id,a.run,a.sequence)=(virtual_signed_events.key_id,virtual_signed_events.run,virtual_signed_events.sequence)
            AND a.payload_hex=virtual_signed_events.payload_hex AND a.signature_hex=virtual_signed_events.signature_hex
            AND a.payload_sha256=virtual_signed_events.payload_sha256)"""
        active=f"""EXISTS (SELECT 1 FROM public.virtual_device_keys k
            JOIN public.forest_asu_set_grants g ON (g.organization_id,g.unit_id,g.set_id,g.user_id)=(k.organization_id,k.unit_id,k.set_id,k.actor_id)
            JOIN public.virtual_device_provision_records r ON r.key_id=k.id
            JOIN public.forest_asu_sets s ON (s.organization_id,s.unit_id,s.id)=(k.organization_id,k.unit_id,k.set_id)
            JOIN public.forest_observation_grants a ON (a.organization_id,a.unit_id,a.user_id)=(k.organization_id,k.unit_id,k.actor_id)
            JOIN public.forest_context_grants x ON (x.organization_id,x.unit_id,x.user_id)=(k.organization_id,k.unit_id,k.actor_id)
            JOIN public.forest_units f ON (f.organization_id,f.id)=(k.organization_id,k.unit_id)
            JOIN public.organizations o ON o.id=k.organization_id
            JOIN public.users u ON u.id=k.actor_id AND u.organization_id=k.organization_id
            WHERE k.id='{KEY}' AND k.active AND g.active AND s.active AND a.active AND x.active AND f.active AND u.active
            AND u.role='FOREST_FIELD' AND o.org_type='FOREST_DEPARTMENT'
            AND r.approved_by IS NOT NULL AND r.approved_at IS NOT NULL AND r.approved_by<>r.registered_by
            AND r.revoked_by IS NULL AND r.revoked_at IS NULL)"""
        c.exec_driver_sql(f'GRANT SELECT, INSERT, UPDATE (observation_id) ON public.virtual_signed_events TO {WRITER}')
        c.exec_driver_sql(f"CREATE POLICY {WRITER}_read ON public.virtual_signed_events FOR SELECT TO {WRITER} USING (key_id='{KEY}')")
        c.exec_driver_sql(f'CREATE POLICY {WRITER}_insert ON public.virtual_signed_events FOR INSERT TO {WRITER} WITH CHECK ({exact} AND {active} AND observation_id IS NULL AND received_at IS NOT NULL)')
        c.exec_driver_sql(f"""CREATE POLICY {WRITER}_link ON public.virtual_signed_events FOR UPDATE TO {WRITER}
            USING ({exact} AND {active}) WITH CHECK ({exact} AND {active} AND EXISTS (
            SELECT 1 FROM public.wildfire_observations o JOIN public.{TABLE} a ON a.event_id=o.client_event_id
            WHERE o.id=virtual_signed_events.observation_id AND a.key_id=virtual_signed_events.key_id
            AND a.run=virtual_signed_events.run AND a.sequence=virtual_signed_events.sequence
            AND o.payload_sha256=a.observation_digest AND o.kind=a.kind AND o.observed_at=a.observed_at AND o.note=a.note))""")
        scope=f"organization_id='{ORG}' AND unit_id='{UNIT}' AND submitted_by='{ACTOR}' AND simulated=true"
        obs=f"""{scope} AND {active} AND EXISTS (SELECT 1 FROM public.{TABLE} a
            JOIN public.virtual_signed_events e ON (e.key_id,e.run,e.sequence)=(a.key_id,a.run,a.sequence)
            WHERE a.event_id=wildfire_observations.client_event_id AND a.kind=wildfire_observations.kind
            AND a.observed_at=wildfire_observations.observed_at AND a.note=wildfire_observations.note
            AND a.observation_digest=wildfire_observations.payload_sha256)"""
        c.exec_driver_sql('ALTER TABLE public.wildfire_observations ENABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'GRANT SELECT, INSERT ON public.wildfire_observations TO {WRITER}')
        c.exec_driver_sql(f'CREATE POLICY {WRITER}_read ON public.wildfire_observations FOR SELECT TO {WRITER} USING ({scope})')
        c.exec_driver_sql(f'CREATE POLICY {WRITER}_insert ON public.wildfire_observations FOR INSERT TO {WRITER} WITH CHECK ({obs})')
        # At commit, inspect the current row, not the earlier INSERT image.
        # Numeric receipts and historical devices are outside this fixture.
        c.exec_driver_sql(f"""CREATE FUNCTION public.observation_probe_complete() RETURNS trigger
            LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
            BEGIN
                IF NEW.key_id='{KEY}' AND NOT EXISTS (
                    SELECT 1 FROM public.virtual_signed_events e
                    JOIN public.wildfire_observations o ON o.id=e.observation_id
                    JOIN public.{TABLE} a ON (a.key_id,a.run,a.sequence)=(e.key_id,e.run,e.sequence)
                    WHERE (e.key_id,e.run,e.sequence)=(NEW.key_id,NEW.run,NEW.sequence)
                    AND o.client_event_id=a.event_id AND o.payload_sha256=a.observation_digest
                    AND o.kind=a.kind AND o.observed_at=a.observed_at AND o.note=a.note
                    AND o.organization_id='{ORG}' AND o.unit_id='{UNIT}' AND o.submitted_by='{ACTOR}' AND o.simulated
                ) THEN RAISE EXCEPTION 'Incomplete observation lifecycle' USING ERRCODE='23514'; END IF;
                RETURN NULL;
            END; $$""")
        c.exec_driver_sql("""CREATE CONSTRAINT TRIGGER observation_probe_complete
            AFTER INSERT OR UPDATE ON public.virtual_signed_events DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW EXECUTE FUNCTION public.observation_probe_complete()""")


def attest_observation(verifier, body, public):
    fields=verified_fields(body,public)
    with verifier.begin() as c:
        c.execute(text(f"""INSERT INTO public.{TABLE}
            (key_id,run,sequence,payload_hex,signature_hex,payload_sha256,event_id,kind,observed_at,note,observation_digest)
            VALUES (:key,:run,:seq,:raw,:sig,:digest,:event,:kind,:observed,:note,:obs_digest)"""),fields)
    return fields


def prove_concurrency_and_revocation(owner, writer, verifier, app, path, headers, private, public):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from fastapi.testclient import TestClient
    body=packet(private,2)
    attest_observation(verifier,body,public)
    barrier=Barrier(2,timeout=10)
    def send():
        with TestClient(app) as client:
            barrier.wait()
            response=client.post(path,json=body,headers=headers)
            return response.status_code,response.json()
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(send) for _ in range(2)]
        results=[f.result(timeout=30) for f in futures]
    require(sorted(code for code,_ in results)==[200,201],'Concurrent replay not serialized')
    ids={data['observation_id'] for _,data in results}
    require(len(ids)==1 and None not in ids,'Concurrent receipt linkage mismatch')
    with writer.begin() as c:
        require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events')==2,'Concurrent receipt count mismatch')
        require(scalar(c,'SELECT count(*) FROM public.wildfire_observations')==2,'Concurrent observation count mismatch')
        require(scalar(c,'SELECT count(DISTINCT observation_id) FROM public.virtual_signed_events')==2,'Concurrent linkage count mismatch')
    # A previously verified event must still be denied after committed revocation.
    third=packet(private,3)
    fields=attest_observation(verifier,third,public)
    with writer.begin() as holder:
        require(scalar(holder,f"SELECT active FROM public.virtual_device_keys WHERE id='{KEY}' FOR SHARE") is True,'Device lock unavailable')
        with owner.begin() as c:
            identity(c)
            c.execute(text("SET LOCAL lock_timeout='500ms'"))
            expect_sqlstate(c,f"UPDATE public.virtual_device_keys SET active=false WHERE id='{KEY}'",'55P03')
    with owner.begin() as c:
        identity(c)
        require(c.execute(text("UPDATE public.virtual_device_keys SET active=false WHERE id=:key AND active"),{'key':KEY}).rowcount==1,'Device revoke failed')
        require(c.execute(text("""UPDATE public.virtual_device_provision_records SET revoked_by='numeric-it',revoked_at='time'
            WHERE key_id=:key AND revoked_by IS NULL"""),{'key':KEY}).rowcount==1,'Revocation provenance missing')
    with TestClient(app) as client:
        require(client.post(path,json=third,headers=headers).status_code==401,'Revoked attested event accepted')
        require(client.post(path,json=body,headers=headers).status_code==401,'Revoked replay accepted')
    with writer.begin() as c:
        sp=c.begin_nested()
        try:
            c.execute(text("""INSERT INTO public.virtual_signed_events
                (key_id,run,sequence,payload_hex,signature_hex,payload_sha256,received_at)
                VALUES (:key,:run,:seq,:raw,:sig,:digest,'time')"""),fields)
        except DBAPIError as exc:
            sp.rollback()
            require(getattr(exc.orig,'sqlstate',None)=='42501','Unexpected direct-write rejection')
        else:
            sp.rollback()
            raise RuntimeError('Revoked direct write accepted')
        require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events')==2,'Revocation changed historical evidence')
        require(scalar(c,'SELECT count(*) FROM public.wildfire_observations')==2,'Revocation changed observations')
    return {'concurrent_replay':'PASSED','committed_revocation':'PASSED','historical_evidence_preserved':True}


def run(owner):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from .auth import Principal,Role,issue_token
    key=Ed25519PrivateKey.generate()
    public=key.public_key().public_bytes_raw()
    passwords={r:token_hex(24) for r in (WRITER,VERIFIER)}
    install(owner,passwords,public)
    writer=create_engine(owner.url.set(username=WRITER,password=passwords[WRITER]),hide_parameters=True)
    verifier=create_engine(owner.url.set(username=VERIFIER,password=passwords[VERIFIER]),hide_parameters=True)
    try:
        body=packet(key,1)
        fields=verified_fields(body,public)
        with verifier.begin() as c:
            check_runtime_role(c)
            try:
                verified_fields({**body,'signature_hex':'0'*128},public)
            except InvalidSignature: pass
            else: raise RuntimeError('Invalid signature accepted')
            c.execute(text(f"""INSERT INTO public.{TABLE}
                (key_id,run,sequence,payload_hex,signature_hex,payload_sha256,event_id,kind,observed_at,note,observation_digest)
                VALUES (:key,:run,:seq,:raw,:sig,:digest,:event,:kind,:observed,:note,:obs_digest)"""),fields)
            expect_sqlstate(c,'INSERT INTO public.virtual_signed_events SELECT * FROM public.virtual_signed_events WHERE false','42501')
        with writer.begin() as c:
            check_runtime_role(c)
            expect_sqlstate(c,f'SET ROLE {VERIFIER}','42501')
            expect_sqlstate(c,f'INSERT INTO public.{TABLE} SELECT * FROM public.{TABLE} WHERE false','42501')
            expect_sqlstate(c,'UPDATE public.virtual_signed_events SET payload_hex=payload_hex WHERE false','42501')
        # A valid attested receipt alone cannot be committed without its observation.
        try:
            with writer.begin() as c:
                c.execute(text("""INSERT INTO public.virtual_signed_events
                    (key_id,run,sequence,payload_hex,signature_hex,payload_sha256,received_at)
                    VALUES (:key,:run,:seq,:raw,:sig,:digest,'time')"""),fields)
        except DBAPIError as exc:
            require(getattr(exc.orig,'sqlstate',None)=='23514','Unexpected deferred rejection')
        else: raise RuntimeError('Incomplete evidence committed')
        with writer.begin() as c:
            require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events')==0,'Failed transaction left receipt')
        app=FastAPI()
        app.include_router(make_signed_router(writer,simulation=True))
        headers={'Authorization':'Bearer '+issue_token(Principal(ACTOR,ORG,Role.FOREST_FIELD),expires_minutes=5)}
        path=f'/api/v1/virtual-lab/units/{UNIT}/telemetry'
        with TestClient(app) as client:
            result=client.post(path,json=body,headers=headers)
            require(result.status_code==201 and result.json()['status']=='OBSERVATION_ONLY','Observation intake failed')
            obs=result.json()['observation_id']
            require(obs is not None,'Observation ID missing')
            replay=client.post(path,json=body,headers=headers)
            require(replay.status_code==200 and replay.json()['observation_id']==obs,'Observation replay mismatch')
        with writer.begin() as c:
            require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events')==1,'Receipt count mismatch')
            require(scalar(c,'SELECT count(*) FROM public.wildfire_observations')==1,'Observation count mismatch')
            require(scalar(c,'SELECT observation_id FROM public.virtual_signed_events')==obs,'Link mismatch')
            expect_sqlstate(c,'UPDATE public.virtual_signed_events SET observation_id=NULL','23514')
            expect_sqlstate(c,'DELETE FROM public.wildfire_observations WHERE false','42501')
        results=prove_concurrency_and_revocation(owner,writer,verifier,app,path,headers,key,public)
        return {**results,'atomic_observation_lifecycle':'PASSED','synthetic':True,'production_role_installed':False}
    finally:
        writer.dispose()
        verifier.dispose()


def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.environment=='test' and RUNTIME.simulation and engine.dialect.name=='postgresql','Disposable lab required')
    check_database(engine,managed=True)
    try:
        result=run(engine)
    except Exception as exc:
        from pathlib import Path
        from traceback import extract_tb
        import re
        state=getattr(getattr(exc,'orig',None),'sqlstate',None)
        print(json.dumps({'observation_failure_type':type(exc).__name__,
            'frames':[f"{x.name}:{x.lineno}" for x in extract_tb(exc.__traceback__) if Path(x.filename).name=='restricted_observation_probe.py'],
            'sqlstate':state if isinstance(state,str) and re.fullmatch('[0-9A-Z]{5}',state) else 'none'}),flush=True)
        raise RuntimeError('Disposable observation acceptance failed') from None
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':main()
