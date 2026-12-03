"""Disposable, separately authenticated gateway receipt writer/verifier.

Static one-key scope, not a production RLS installation. The verifier is
trusted to attest only independently verified packets. SQL matches exact
attestation bytes; PostgreSQL does not itself verify Ed25519 signatures.
"""
from datetime import datetime,timezone
from secrets import token_hex
import json
from sqlalchemy import create_engine,text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from fastapi import FastAPI
from fastapi.testclient import TestClient
from .auth import Role
from .gateway_native_probe import ORG,UNIT,SET,ACTOR,BASE,SCOPE,headers
from .gateway_diagnostics import make_gateway_router,binding_digest
from .edge_oem_capture import capture
from .signed_oem_diagnostics import sign_capture,verify_signed_capture
from .oem_interoperability import PROFILES
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .schema_readiness import check_database,check_runtime_role

KEY='gateway-mediated-key'
GATEWAY='gateway-mediated'
WRITER='aranya_gateway_writer'
VERIFIER='aranya_gateway_verifier'
TABLE='gateway_probe_attestations'
RUN='gateway-mediated'
IDENT=dict(actor_id=ACTOR,gateway_id=GATEWAY,key_id=KEY)
PATH=BASE+'/'+KEY+'/diagnostics'
FIELDS=('key_id','run','sequence','payload_hex','signature_hex','payload_sha256','capture_sha256')
INSERT=text('INSERT INTO public.forest_gateway_diagnostic_receipts ('+','.join(FIELDS)+',received_at) VALUES ('+
    ','.join(':'+k for k in FIELDS)+',:received_at)')

def packet(private,sequence):
    record=capture(**SCOPE,run=RUN,sequence=sequence,profiles=list(PROFILES))
    return sign_capture(record,**SCOPE,**IDENT,private_key=private)

def install(owner,passwords,private):
    scope=f"organization_id='{ORG}' AND unit_id='{UNIT}'"
    own=scope+f" AND user_id='{ACTOR}'"
    key_scope=scope+f" AND set_id='{SET}' AND operator_id='{ACTOR}' AND key_id='{KEY}'"
    policies={
        'organizations':f"id='{ORG}'",
        'users':f"organization_id='{ORG}' AND id='{ACTOR}'",
        'forest_units':f"organization_id='{ORG}' AND id='{UNIT}'",
        'forest_context_grants':own,
        'forest_asu_sets':scope+f" AND id='{SET}'",
        'forest_asu_set_grants':own+f" AND set_id='{SET}'",
        'forest_gateway_grants':own+f" AND set_id='{SET}' AND action='SUBMIT'",
        'forest_gateway_keys':key_scope,
    }
    row=dict(key_id=KEY,organization_id=ORG,unit_id=UNIT,set_id=SET,operator_id=ACTOR,
        gateway_id=GATEWAY,public_key_hex=private.public_key().public_bytes_raw().hex())
    with owner.begin() as c:
        identity(c)
        for role,password in passwords.items():
            require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:r',{'r':role})==0,'Probe role exists')
            c.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.exec_driver_sql(f'GRANT CONNECT ON DATABASE aranya_lab TO {role}')
            c.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {role}')
            c.exec_driver_sql(f'GRANT SELECT ON public.alembic_version TO {role}')
        c.execute(text("""INSERT INTO public.forest_gateway_keys
            (key_id,organization_id,unit_id,set_id,operator_id,gateway_id,public_key_hex,binding_sha256,
            registered_by,registered_at,approved_by,approved_at)
            VALUES (:key_id,:organization_id,:unit_id,:set_id,:operator_id,:gateway_id,:public_key_hex,:digest,'it','time','reviewer','time')"""),
            {**row,'digest':binding_digest(row)})
        for table,predicate in policies.items():
            c.exec_driver_sql(f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY')
            if not scalar(c,"SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name=:t AND column_name='probe_lock_marker')",{'t':table}):
                c.exec_driver_sql(f'ALTER TABLE public.{table} ADD COLUMN probe_lock_marker boolean NOT NULL DEFAULT false CHECK (probe_lock_marker=false)')
            c.exec_driver_sql(f'GRANT SELECT, UPDATE (probe_lock_marker) ON public.{table} TO {WRITER}')
            c.exec_driver_sql(f'CREATE POLICY {WRITER}_read ON public.{table} FOR SELECT TO {WRITER} USING ({predicate})')
            c.exec_driver_sql(f'CREATE POLICY {WRITER}_lock ON public.{table} FOR UPDATE TO {WRITER} USING ({predicate}) WITH CHECK (false)')
        c.exec_driver_sql(f'GRANT SELECT ON public.forest_gateway_keys TO {VERIFIER}')
        c.exec_driver_sql(f'CREATE POLICY {VERIFIER}_key ON public.forest_gateway_keys FOR SELECT TO {VERIFIER} USING ({key_scope})')
        c.exec_driver_sql(f"""CREATE TABLE public.{TABLE} (
            key_id varchar(36) NOT NULL REFERENCES public.forest_gateway_keys(key_id),
            run varchar(40) NOT NULL, sequence integer NOT NULL CHECK(sequence BETWEEN 1 AND 10000),
            payload_hex text NOT NULL, signature_hex varchar(128) NOT NULL,
            payload_sha256 varchar(64) NOT NULL, capture_sha256 varchar(64) NOT NULL,
            PRIMARY KEY(key_id,run,sequence), CHECK(key_id='{KEY}' AND run='{RUN}'))""")
        c.exec_driver_sql(f'REVOKE ALL ON public.{TABLE} FROM PUBLIC')
        c.exec_driver_sql(f'GRANT SELECT ON public.{TABLE} TO {WRITER}')
        c.exec_driver_sql(f'GRANT SELECT, INSERT ON public.{TABLE} TO {VERIFIER}')
        equal=' AND '.join(f'a.{k}=forest_gateway_diagnostic_receipts.{k}' for k in FIELDS)
        active=f"""EXISTS (SELECT 1 FROM public.forest_gateway_keys k
            JOIN public.forest_gateway_grants q ON (q.organization_id,q.unit_id,q.set_id,q.user_id)=(k.organization_id,k.unit_id,k.set_id,k.operator_id)
            JOIN public.forest_asu_set_grants g ON (g.organization_id,g.unit_id,g.set_id,g.user_id)=(k.organization_id,k.unit_id,k.set_id,k.operator_id)
            JOIN public.forest_context_grants x ON (x.organization_id,x.unit_id,x.user_id)=(k.organization_id,k.unit_id,k.operator_id)
            JOIN public.forest_asu_sets s ON (s.organization_id,s.unit_id,s.id)=(k.organization_id,k.unit_id,k.set_id)
            JOIN public.forest_units f ON (f.organization_id,f.id)=(k.organization_id,k.unit_id)
            JOIN public.organizations o ON o.id=k.organization_id
            JOIN public.users u ON u.id=k.operator_id AND u.organization_id=k.organization_id
            WHERE k.key_id=forest_gateway_diagnostic_receipts.key_id AND q.action='SUBMIT'
            AND q.active AND g.active AND x.active AND s.active AND f.active AND u.active
            AND u.role='FOREST_FIELD' AND o.org_type='FOREST_DEPARTMENT'
            AND k.approved_by IS NOT NULL AND k.approved_at IS NOT NULL AND k.approved_by<>k.registered_by
            AND k.revoked_by IS NULL AND k.revoked_at IS NULL)"""
        c.exec_driver_sql(f'GRANT SELECT, INSERT ON public.forest_gateway_diagnostic_receipts TO {WRITER}')
        c.exec_driver_sql(f"CREATE POLICY {WRITER}_receipt_read ON public.forest_gateway_diagnostic_receipts FOR SELECT TO {WRITER} USING (key_id='{KEY}')")
        c.exec_driver_sql(f"""CREATE POLICY {WRITER}_receipt_insert ON public.forest_gateway_diagnostic_receipts
            FOR INSERT TO {WRITER} WITH CHECK (key_id='{KEY}' AND {active}
            AND EXISTS (SELECT 1 FROM public.{TABLE} a WHERE {equal}))""")

def attest(verifier,body):
    with verifier.begin() as c:
        row=c.execute(text('SELECT * FROM public.forest_gateway_keys WHERE key_id=:k'),{'k':KEY}).mappings().one()
        require(row['binding_sha256']==binding_digest(row),'Binding mismatch')
        require(row['approved_by'] is not None and row['revoked_by'] is None,'Inactive credential')
        verified=verify_signed_capture(body,**SCOPE,**IDENT,
            public_key=Ed25519PublicKey.from_public_bytes(bytes.fromhex(row['public_key_hex'])))
        cap=verified['capture']
        fields=dict(key_id=KEY,run=cap['scope']['run'],sequence=cap['sequence'],**body,
            payload_sha256=verified['payload_sha256'],capture_sha256=cap['capture_sha256'])
        c.execute(text('INSERT INTO public.'+TABLE+' ('+','.join(FIELDS)+') VALUES ('+
            ','.join(':'+k for k in FIELDS)+') ON CONFLICT (key_id,run,sequence) DO NOTHING'),fields)
        prior=c.execute(text('SELECT '+','.join(FIELDS)+' FROM public.'+TABLE+
            ' WHERE key_id=:key_id AND run=:run AND sequence=:sequence'),fields).mappings().one()
        if any(prior[k]!=fields[k] for k in FIELDS):
            raise ValueError('Attestation identity conflict')
    return {**fields,'received_at':datetime.now(timezone.utc).isoformat()}

def deny_insert(c,fields):
    sp=c.begin_nested()
    try:
        c.execute(INSERT,fields)
    except DBAPIError as exc:
        sp.rollback()
        require(getattr(exc.orig,'sqlstate',None)=='42501','Unexpected insert rejection')
    else:
        sp.rollback()
        raise RuntimeError('Unattested or revoked receipt inserted')

def run(owner):
    private=Ed25519PrivateKey.generate()
    passwords={r:token_hex(24) for r in (WRITER,VERIFIER)}
    install(owner,passwords,private)
    writer=create_engine(owner.url.set(username=WRITER,password=passwords[WRITER]),poolclass=NullPool,hide_parameters=True)
    verifier=create_engine(owner.url.set(username=VERIFIER,password=passwords[VERIFIER]),poolclass=NullPool,hide_parameters=True)
    try:
        for db in (writer,verifier):
            check_database(db,managed=True,require_restricted_role=True)
        first=packet(private,1)
        try:
            attest(verifier,{**first,'signature_hex':'0'*128})
        except ValueError:pass
        else:raise RuntimeError('Verifier accepted forged signature')
        fields=attest(verifier,first)
        with writer.begin() as c:
            check_runtime_role(c)
            require(scalar(c,'SELECT count(*) FROM public.forest_gateway_keys')==1,'Key scope leak')
            require(scalar(c,'SELECT count(*) FROM public.forest_gateway_diagnostic_receipts')==0,'Receipt scope leak')
            for change in ({'signature_hex':'0'*128},{'sequence':2},{'capture_sha256':'a'*64},{'payload_sha256':'b'*64}):
                deny_insert(c,{**fields,**change})
            for sql in (f'INSERT INTO public.{TABLE} SELECT * FROM public.{TABLE} WHERE false',
                'UPDATE public.forest_gateway_keys SET revoked_at=NULL WHERE false',
                'DELETE FROM public.forest_gateway_diagnostic_receipts WHERE false',
                'SELECT * FROM public.virtual_signed_events','SET ROLE '+VERIFIER):
                expect_sqlstate(c,sql,'42501')
        with verifier.begin() as c:
            expect_sqlstate(c,'INSERT INTO public.forest_gateway_diagnostic_receipts SELECT * FROM public.forest_gateway_diagnostic_receipts WHERE false','42501')
        app=FastAPI();app.include_router(make_gateway_router(writer,simulation=True))
        h=headers(ACTOR,Role.FOREST_FIELD)
        with TestClient(app) as client:
            r=client.post(PATH,json=first,headers=h)
            require(r.status_code==201 and r.json()['status']=='DIAGNOSTIC_FIXTURE_ONLY','Restricted receipt API failed')
            again=client.post(PATH,json=first,headers=h)
            require(again.status_code==200 and again.json()==r.json(),'Restricted replay mismatch')
            require(client.post(BASE.replace('/'+SET+'/','/gateway-decoy/')+'/'+KEY+'/diagnostics',json=first,headers=h).status_code==404,'Cross-set access accepted')
        from .gateway_tls_acceptance import prove_tls_delivery
        tls=prove_tls_delivery(writer,verifier,app,h,private)
        second=packet(private,2);next_fields=attest(verifier,second)
        with writer.begin() as holder:
            require(scalar(holder,'SELECT approved_by IS NOT NULL FROM public.forest_gateway_keys WHERE key_id=:k FOR SHARE',{'k':KEY}),'Restricted key lock failed')
            with owner.begin() as contender:
                identity(contender)
                contender.exec_driver_sql("SET LOCAL lock_timeout='500ms'")
                expect_sqlstate(contender,f"UPDATE public.forest_gateway_keys SET revoked_by='it',revoked_at='time' WHERE key_id='{KEY}'",'55P03')
        with owner.begin() as c:
            identity(c)
            c.execute(text("UPDATE public.forest_gateway_keys SET revoked_by='it',revoked_at='time' WHERE key_id=:k"),{'k':KEY})
        with TestClient(app) as client:
            for body in (first,second):
                require(client.post(PATH,json=body,headers=h).status_code==401,'Revoked gateway accepted')
        with writer.begin() as c:
            deny_insert(c,next_fields)
            require(scalar(c,'SELECT count(*) FROM public.forest_gateway_diagnostic_receipts')==2,'Historical receipt changed')
        return {**tls,'restricted_gateway_write':True,'independent_verifier':True,'revoked_attestation_denied':True,
            'direct_sql_signature_verification':False,'production_roles_changed':False,'synthetic':True}
    finally:
        writer.dispose();verifier.dispose()

def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test' and engine.dialect.name=='postgresql','Disposable native lab required')
    check_database(engine,managed=True)
    try:result=run(engine)
    except Exception as exc:
        from pathlib import Path
        from traceback import extract_tb
        import re
        state=getattr(getattr(exc,'orig',None),'sqlstate',None)
        print(json.dumps({'gateway_write_failure_type':type(exc).__name__,
            'frames':[f'{x.name}:{x.lineno}' for x in extract_tb(exc.__traceback__) if Path(x.filename).name=='gateway_write_probe.py'],
            'sqlstate':state if isinstance(state,str) and re.fullmatch('[0-9A-Z]{5}',state) else None}),flush=True)
        raise RuntimeError('Restricted gateway write acceptance failed') from None
    print(json.dumps(result,sort_keys=True))

if __name__=='__main__':main()
