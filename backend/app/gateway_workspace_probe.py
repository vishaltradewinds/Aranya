"""Disposable native gateway workspace reader; no production RLS installation."""
import json
from secrets import token_hex
from sqlalchemy import create_engine,text
from sqlalchemy.pool import NullPool
from fastapi import FastAPI
from fastapi.testclient import TestClient
from .auth import Role
from .gateway_native_probe import ORG,UNIT,SET,ACTOR,headers
from .gateway_workspace import make_gateway_workspace_router,SCOPE
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .schema_readiness import check_database,check_runtime_role

LOGIN='aranya_gateway_workspace_reader'
PATH=f'/api/v1/forest/units/{UNIT}/gateway-workspace'

def install(owner,password):
    scope=f"organization_id='{ORG}' AND unit_id='{UNIT}'"
    own=scope+f" AND user_id='{ACTOR}'"
    set_scope=own+f" AND set_id='{SET}'"
    policies={
        'organizations':f"id='{ORG}'",
        'users':f"organization_id='{ORG}' AND id='{ACTOR}'",
        'forest_units':f"organization_id='{ORG}' AND id='{UNIT}'",
        'forest_context_grants':own,
        'forest_asu_sets':scope+f" AND id='{SET}'",
        'forest_asu_set_grants':set_scope,
        'forest_gateway_read_grants':set_scope,
    }
    authority=SCOPE
    for param,value in (('org',ORG),('unit',UNIT),('actor',ACTOR),('role','FOREST_FIELD')):
        authority=authority.replace(':'+param,"'"+value+"'")
    authority=f"EXISTS ({authority} AND s.id='{SET}')"
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:r',{'r':LOGIN})==0,'Reader exists')
        c.exec_driver_sql(f"CREATE ROLE {LOGIN} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.exec_driver_sql(f'GRANT CONNECT ON DATABASE aranya_lab TO {LOGIN}')
        c.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {LOGIN}')
        c.exec_driver_sql(f'GRANT SELECT ON public.alembic_version TO {LOGIN}')
        for table,pred in policies.items():
            c.exec_driver_sql(f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY')
            if not scalar(c,"SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name=:t AND column_name='probe_lock_marker')",{'t':table}):
                c.exec_driver_sql(f'ALTER TABLE public.{table} ADD COLUMN probe_lock_marker boolean NOT NULL DEFAULT false CHECK (probe_lock_marker=false)')
            c.exec_driver_sql(f'GRANT SELECT, UPDATE (probe_lock_marker) ON public.{table} TO {LOGIN}')
            c.exec_driver_sql(f'CREATE POLICY {LOGIN}_read ON public.{table} FOR SELECT TO {LOGIN} USING ({pred})')
            c.exec_driver_sql(f'CREATE POLICY {LOGIN}_lock ON public.{table} FOR UPDATE TO {LOGIN} USING ({pred}) WITH CHECK (false)')
        for table,pred in (
            ('forest_gateway_keys',scope+f" AND set_id='{SET}' AND {authority}"),
            ('forest_gateway_diagnostic_receipts','EXISTS (SELECT 1 FROM public.forest_gateway_keys k WHERE k.key_id=forest_gateway_diagnostic_receipts.key_id)')):
            c.exec_driver_sql(f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY')
            c.exec_driver_sql(f'GRANT SELECT ON public.{table} TO {LOGIN}')
            c.exec_driver_sql(f'CREATE POLICY {LOGIN}_read ON public.{table} FOR SELECT TO {LOGIN} USING ({pred})')

def run(owner):
    password=token_hex(24)
    install(owner,password)
    reader=create_engine(owner.url.set(username=LOGIN,password=password),poolclass=NullPool,hide_parameters=True)
    grant=dict(org=ORG,unit=UNIT,set=SET,actor=ACTOR)
    grant_where="organization_id=:org AND unit_id=:unit AND set_id=:set AND user_id=:actor"
    app=FastAPI();app.include_router(make_gateway_workspace_router(reader,simulation=True))
    h=headers(ACTOR,Role.FOREST_FIELD)
    try:
        check_database(reader,managed=True,require_restricted_role=True)
        with reader.begin() as c:
            check_runtime_role(c)
            keys=set(c.execute(text('SELECT key_id FROM public.forest_gateway_keys')).scalars())
            require(keys=={'gateway-native-key','gateway-mediated-key','browser-gateway-key'},'Unexpected visible gateway keys')
            require(scalar(c,'SELECT count(*) FROM public.forest_gateway_diagnostic_receipts')==5,'Unexpected visible receipts')
            for sql in ('UPDATE public.forest_gateway_read_grants SET active=false WHERE false',
                'UPDATE public.forest_gateway_keys SET revoked_at=NULL WHERE false',
                'INSERT INTO public.forest_gateway_diagnostic_receipts SELECT * FROM public.forest_gateway_diagnostic_receipts WHERE false',
                'DELETE FROM public.forest_gateway_diagnostic_receipts WHERE false',
                'TRUNCATE public.forest_gateway_diagnostic_receipts',
                'SELECT * FROM public.virtual_signed_events','SET ROLE aranya_lab'):
                expect_sqlstate(c,sql,'42501')
        with TestClient(app) as client:
            result=client.get(PATH,headers=h)
            require(result.status_code==200,'Restricted workspace denied')
            data=result.json()
            require(len(data['items'])==1 and data['items'][0]['id']==SET,'Workspace scope leak')
            rows=data['items'][0]['keys']
            require({x['key_id'] for x in rows}==keys,'Workspace key scope mismatch')
            require(all(x['status']=='REVOKED' and x['latest_verified_receipt'] is not None and x['physical_health_verified'] is False and not x['can_approve'] and not x['can_revoke'] for x in rows),'Incorrect historical workspace status')
        with reader.begin() as holder:
            require(scalar(holder,'SELECT active FROM public.forest_gateway_read_grants WHERE '+grant_where+' FOR SHARE',grant) is True,'Read grant lock unavailable')
            with owner.begin() as c:
                identity(c)
                c.exec_driver_sql("SET LOCAL lock_timeout='500ms'")
                expect_sqlstate(c,f"UPDATE public.forest_gateway_read_grants SET active=false WHERE organization_id='{ORG}' AND unit_id='{UNIT}' AND set_id='{SET}' AND user_id='{ACTOR}'",'55P03')
        with owner.begin() as c:
            identity(c)
            require(c.execute(text('UPDATE public.forest_gateway_read_grants SET active=false WHERE '+grant_where),grant).rowcount==1,'Read revocation failed')
        try:
            with reader.begin() as c:
                require(scalar(c,'SELECT count(*) FROM public.forest_gateway_keys')==0,'Revoked reader sees keys')
                require(scalar(c,'SELECT count(*) FROM public.forest_gateway_diagnostic_receipts')==0,'Revoked reader sees receipts')
            with TestClient(app) as client:
                r=client.get(PATH,headers=h)
                require(r.status_code==200 and r.json()['items']==[],'Revoked read grant disclosed evidence')
        finally:
            with owner.begin() as c:
                identity(c)
                c.execute(text('UPDATE public.forest_gateway_read_grants SET active=true WHERE '+grant_where),grant)
        return {'restricted_gateway_workspace':True,'historical_receipts_visible':5,'read_grant_revocation':True,
            'read_grant_lock':True,'direct_sql_read_isolation':True,'production_roles_changed':False,'synthetic':True}
    finally:reader.dispose()

def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test' and engine.dialect.name=='postgresql','Disposable native lab required')
    check_database(engine,managed=True)
    try:result=run(engine)
    except Exception as exc:
        from traceback import extract_tb
        from pathlib import Path
        import re
        state=getattr(getattr(exc,'orig',None),'sqlstate',None)
        print(json.dumps({'gateway_workspace_failure_type':type(exc).__name__,
            'frames':[f'{x.name}:{x.lineno}' for x in extract_tb(exc.__traceback__) if Path(x.filename).name=='gateway_workspace_probe.py'],
            'sqlstate':state if isinstance(state,str) and re.fullmatch('[0-9A-Z]{5}',state) else None}),flush=True)
        raise RuntimeError('Restricted gateway workspace acceptance failed') from None
    print(json.dumps(result,sort_keys=True))

if __name__=='__main__':main()
