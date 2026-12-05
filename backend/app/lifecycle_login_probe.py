"""Disposable direct-login lifecycle read qualification, no production grants."""
import json
from secrets import token_hex
from sqlalchemy import create_engine,text
from sqlalchemy.pool import NullPool
from fastapi import FastAPI,Depends,HTTPException
from fastapi.testclient import TestClient
from .auth import Principal,Role,current_forest_principal,issue_token
from .schema_readiness import check_runtime_role
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .lifecycle_read_probe import ORG,UNIT,ACTOR,TABLES,LOCK_TABLES,LEDGERS,predicate
from .wildfire_lifecycle import make_lifecycle_router

LOGIN='aranya_lifecycle_direct'
PATH='/api/v1/wildfire/units/'+UNIT+'/incident-lifecycle'

def setup(owner,password):
    require(len(password)==64 and all(x in '0123456789abcdef' for x in password),'Invalid temporary credential')
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:r',{'r':LOGIN})==0,'Role exists')
        require(scalar(c,'SELECT count(*) FROM public.wildfire_synthetic_recovery')==1,'Populated lab required')
        for table in TABLES:
            require(scalar(c,'SELECT NOT relrowsecurity FROM pg_class WHERE oid=to_regclass(:t)',{'t':'public.'+table}),'Existing RLS')
            require(scalar(c,"SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename=:t",{'t':table})==0,'Existing policies')
        c.exec_driver_sql(f"CREATE ROLE {LOGIN} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.execute(text(f'GRANT CONNECT ON DATABASE aranya_lab TO {LOGIN}'))
        c.execute(text(f'GRANT USAGE ON SCHEMA public TO {LOGIN}'))
        for table in TABLES:
            condition=predicate(table,ORG,UNIT)
            c.execute(text(f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY'))
            c.execute(text(f'GRANT SELECT ON public.{table} TO {LOGIN}'))
            c.execute(text(f'CREATE POLICY {LOGIN}_read ON public.{table} FOR SELECT TO {LOGIN} USING ({condition})'))
            if table in LOCK_TABLES:
                c.execute(text(f'ALTER TABLE public.{table} ADD COLUMN lifecycle_direct_lock boolean NOT NULL DEFAULT false CHECK (lifecycle_direct_lock=false)'))
                c.execute(text(f'GRANT UPDATE(lifecycle_direct_lock) ON public.{table} TO {LOGIN}'))
                c.execute(text(f'CREATE POLICY {LOGIN}_lock ON public.{table} FOR UPDATE TO {LOGIN} USING ({condition}) WITH CHECK ({condition})'))

def cleanup(owner):
    with owner.begin() as c:
        identity(c)
        for table in TABLES:
            c.execute(text(f'DROP POLICY {LOGIN}_read ON public.{table}'))
            if table in LOCK_TABLES:
                c.execute(text(f'DROP POLICY {LOGIN}_lock ON public.{table}'))
                c.execute(text(f'ALTER TABLE public.{table} DROP COLUMN lifecycle_direct_lock'))
            c.execute(text(f'ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY'))
        c.execute(text(f'DROP OWNED BY {LOGIN}'))
        c.execute(text(f'DROP ROLE {LOGIN}'))
        require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:r',{'r':LOGIN})==0,'Login retained')
        require(scalar(c,'SELECT count(*) FROM public.wildfire_synthetic_recovery')==1,'Recovery source altered')

def probe(owner):
    password=token_hex(32)
    try:
        setup(owner,password)
    except Exception:
        raise RuntimeError('Lifecycle direct-login setup failed') from None
    engine=None
    checks=0
    try:
        engine=create_engine(owner.url.set(username=LOGIN,password=password),poolclass=NullPool,hide_parameters=True)
        actor=Principal(ACTOR,ORG,Role.FOREST_SCIENCE)
        with engine.begin() as c:
            check_runtime_role(c)
            require(tuple(c.execute(text('SELECT current_database(),session_user,current_user')).one())==('aranya_lab',LOGIN,LOGIN),'Unexpected login identity')
            checks+=2
            for statement in ('SET ROLE aranya_lab','SELECT * FROM public.lots',
                'UPDATE public.forest_recovery_grants SET active=false WHERE false',
                'UPDATE public.users SET role=role WHERE false',
                'CREATE TABLE public.lifecycle_forbidden(id integer)'):
                expect_sqlstate(c,statement,'42501')
                checks+=1
            for table in LEDGERS:
                for statement in (f'INSERT INTO public.{table} SELECT * FROM public.{table} WHERE false',
                    f'DELETE FROM public.{table} WHERE false',f'TRUNCATE public.{table}'):
                    expect_sqlstate(c,statement,'42501')
                    checks+=1
        app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
        def bound(principal:Principal=Depends(current_forest_principal)):
            if (principal.user_id,principal.organization_id,principal.role)!=(actor.user_id,actor.organization_id,actor.role):
                raise HTTPException(404,'Lifecycle context not found')
            return principal
        app.include_router(make_lifecycle_router(engine,simulation=True),dependencies=[Depends(bound)])
        require(set(app.openapi()['paths'])=={'/api/v1/wildfire/units/{unit_id}/incident-lifecycle'},'Unexpected route')
        checks+=1
        headers={'Authorization':'Bearer '+issue_token(actor,expires_minutes=5)}
        wrong={'Authorization':'Bearer '+issue_token(Principal('field',ORG,Role.FOREST_FIELD),expires_minutes=5)}
        with TestClient(app) as client:
            first=client.get(PATH,headers=headers)
            require(first.status_code==200,'Lifecycle unavailable')
            data=first.json()
            require(data['simulated'] is True and len(data['items'])==1 and data['items'][0]['stage']=='RECOVERY_ASSESSMENT_DECLARED' and data['items'][0]['next_action'] is None,'Unexpected lifecycle projection')
            require(first.headers.get('Cache-Control')=='no-store','Cache boundary absent')
            checks+=3
            for path,h,status in ((PATH,wrong,404),(PATH,{},401),(PATH.replace(UNIT,'lifecycle-decoy-beat'),headers,404),('/docs',headers,404),('/openapi.json',headers,404)):
                require(client.get(path,headers=h).status_code==status,'Unexpected read access')
                checks+=1
            require(client.post(PATH,headers=headers,json={}).status_code==405,'Unexpected mutation method')
            checks+=1
            q=dict(org=ORG,unit=UNIT,actor=ACTOR)
            stmt=text('UPDATE public.forest_recovery_grants SET active=:active WHERE organization_id=:org AND unit_id=:unit AND user_id=:actor')
            with owner.begin() as c:
                identity(c)
                require(c.execute(stmt,{**q,'active':False}).rowcount==1,'Grant revocation failed')
            try:
                require(client.get(PATH,headers=headers).status_code==404,'Stale token retained authority')
                checks+=1
            finally:
                with owner.begin() as c:
                    identity(c)
                    require(c.execute(stmt,{**q,'active':True}).rowcount==1,'Grant restoration failed')
            require(client.get(PATH,headers=headers).json()==data,'Restored readback mismatch')
            checks+=1
    finally:
        if engine is not None: engine.dispose()
        cleanup(owner)
    return checks

def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test' and engine.dialect.name=='postgresql','Disposable lab required')
    print(json.dumps(dict(lifecycle_direct_login_checks=probe(engine),production_rls_installed=False,
        lifecycle_write_mediation_verified=False,network_http_verified=False),sort_keys=True))

if __name__=='__main__':main()
