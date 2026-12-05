"""Actual restricted-login acceptance for existing read-only forest routers.
Only for disposable native lab; no permanent production policy installation.
"""
import json
from secrets import token_hex
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from .db_security_probe import identity, scalar, require, expect_sqlstate

ROLES = ('aranya_read_a', 'aranya_read_b')
TENANTS = ('synthetic-lab', 'synthetic-login-probe')
USERS = ('field', 'login-probe-field')
UNIT = 'synthetic-beat'
SET = 'asu-01'
OTHER_UNIT = 'synthetic-scope-decoy'
OTHER_SET = 'asu-decoy'
PREDICATES = {
    'organizations': 'id = {tenant}',
    'users': 'organization_id = {tenant}',
    'forest_units': 'organization_id = {tenant} AND id = {unit}',
    'forest_context_grants': 'organization_id = {tenant} AND unit_id = {unit}',
    'forest_asu_sets': 'organization_id = {tenant} AND unit_id = {unit} AND id = {asu}',
    'forest_asu_set_grants': 'organization_id = {tenant} AND unit_id = {unit} AND set_id = {asu}',
    'forest_device_admin_grants': 'organization_id = {tenant} AND unit_id = {unit} AND set_id = {asu}',
    'virtual_device_keys': 'organization_id = {tenant} AND unit_id = {unit} AND set_id = {asu}',
    'virtual_device_provision_records': 'EXISTS (SELECT 1 FROM public.virtual_device_keys k WHERE k.id=virtual_device_provision_records.key_id AND k.organization_id={tenant} AND k.unit_id={unit} AND k.set_id={asu})',
    'virtual_signed_events': 'EXISTS (SELECT 1 FROM public.virtual_device_keys k WHERE k.id=virtual_signed_events.key_id AND k.organization_id={tenant} AND k.unit_id={unit} AND k.set_id={asu})',
}


def policy_sql(table, role, tenant):
    if table not in PREDICATES or (role,tenant) not in tuple(zip(ROLES,TENANTS)):
        raise ValueError('Unknown policy scope')
    condition=PREDICATES[table].format(tenant="'"+tenant+"'",unit="'"+UNIT+"'",asu="'"+SET+"'")
    return f'CREATE POLICY {role}_read ON public.{table} FOR SELECT TO {role} USING ({condition})'


def setup(engine, passwords):
    with engine.begin() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname IN ('aranya_read_a','aranya_read_b')")==0,'Probe roles exist')
        require(scalar(c,'SELECT count(*) FROM public.organizations')==1,'Unexpected organization fixture')
        for table in PREDICATES:
            require(scalar(c,'SELECT NOT relrowsecurity FROM pg_class WHERE oid=to_regclass(:table)',{'table':'public.'+table}),'Existing RLS')
            require(scalar(c,"SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename=:table",{'table':table})==0,'Existing policies')
        p=dict(org=TENANTS[1],user=USERS[1],unit=UNIT)
        c.execute(text("INSERT INTO public.organizations(id,name,org_type,created_at) VALUES (:org,'Other synthetic tenant','FOREST_DEPARTMENT',now())"),p)
        c.execute(text("INSERT INTO public.users(id,organization_id,name,role,active,created_at) VALUES (:user,:org,'Other field','FOREST_FIELD',true,now())"),p)
        c.execute(text("INSERT INTO public.forest_units(organization_id,id,name,kind,active) VALUES (:org,:unit,'Other synthetic beat','BEAT',true)"),p)
        c.execute(text("INSERT INTO public.forest_context_grants VALUES (:org,:unit,:user,true)"),p)
        c.execute(text("INSERT INTO public.forest_asu_sets VALUES (:org,:unit,'asu-01','Other synthetic ASU',true)"),p)
        c.execute(text("INSERT INTO public.forest_asu_set_grants VALUES (:org,:unit,'asu-01',:user,true)"),p)
        # Deliberately grant decoy scopes to the same users. Database login
        # remains narrower than application grants; no device/evidence writes.
        for tenant,user in zip(TENANTS,USERS):
            q=dict(org=tenant,user=user,unit=OTHER_UNIT,other=OTHER_SET,allowed=UNIT)
            c.execute(text("INSERT INTO public.forest_units(organization_id,id,name,kind,active) VALUES (:org,:unit,'Same tenant decoy beat','BEAT',true)"),q)
            c.execute(text("INSERT INTO public.forest_context_grants VALUES (:org,:unit,:user,true)"),q)
            for unit,asu in ((OTHER_UNIT,SET),(UNIT,OTHER_SET)):
                scope={**q,'unit':unit,'set':asu}
                c.execute(text("INSERT INTO public.forest_asu_sets VALUES (:org,:unit,:set,'Same tenant decoy set',true)"),scope)
                c.execute(text("INSERT INTO public.forest_asu_set_grants VALUES (:org,:unit,:set,:user,true)"),scope)
        for role,tenant in zip(ROLES,TENANTS):
            # Passwords originate only from token_hex in this process, not user input.
            c.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{passwords[role]}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.execute(text(f'GRANT CONNECT ON DATABASE aranya_lab TO {role}'))
            c.execute(text(f'GRANT USAGE ON SCHEMA public TO {role}'))
            c.execute(text(f'GRANT SELECT ON public.alembic_version TO {role}'))
            for table in PREDICATES:
                c.execute(text(f'GRANT SELECT ON public.{table} TO {role}'))
                c.execute(text(policy_sql(table,role,tenant)))
        for table in PREDICATES:
            c.execute(text(f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY'))


def cleanup(engine):
    with engine.begin() as c:
        identity(c)
        for table in PREDICATES:
            for role in ROLES:
                c.execute(text(f'DROP POLICY {role}_read ON public.{table}'))
            c.execute(text(f'ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY'))
        for role in ROLES:
            c.execute(text(f'DROP OWNED BY {role}'))
            c.execute(text(f'DROP ROLE {role}'))
        # Remove only the original tenant's exact decoys; the other tenant
        # is removed by the existing scoped cleanup below.
        q=dict(org=TENANTS[0],unit=OTHER_UNIT,allowed=UNIT,other=OTHER_SET)
        for table,column in (('forest_asu_set_grants','set_id'),('forest_asu_sets','id')):
            c.execute(text(f'DELETE FROM public.{table} WHERE organization_id=:org AND (unit_id=:unit OR (unit_id=:allowed AND {column}=:other))'),q)
        c.execute(text('DELETE FROM public.forest_context_grants WHERE organization_id=:org AND unit_id=:unit'),q)
        c.execute(text('DELETE FROM public.forest_units WHERE organization_id=:org AND id=:unit'),q)
        for table in ('forest_asu_set_grants','forest_asu_sets','forest_context_grants','forest_units','users'):
            c.execute(text(f'DELETE FROM public.{table} WHERE organization_id=:org'),{'org':TENANTS[1]})
        c.execute(text('DELETE FROM public.organizations WHERE id=:org'),{'org':TENANTS[1]})
        require(scalar(c,'SELECT count(*) FROM public.organizations')==1,'Tenant cleanup failed')
        require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events')==6,'Evidence changed')
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname IN ('aranya_read_a','aranya_read_b')")==0,'Role cleanup failed')


def check_login(c, role, tenant, receipt_count):
    require(tuple(c.execute(text('SELECT current_database(),session_user,current_user')).one())==('aranya_lab',role,role),'Not a restricted direct login')
    require(scalar(c,'SELECT NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication) AND rolcanlogin FROM pg_roles WHERE rolname=current_user'),'Unsafe login')
    require(scalar(c,"SELECT count(*) FROM pg_class WHERE relowner=(SELECT oid FROM pg_roles WHERE rolname=current_user)")==0,'Runtime owns relations')
    require(scalar(c,'SELECT id FROM public.organizations')==tenant,'Wrong organization visibility')
    require(scalar(c,'SELECT organization_id FROM public.forest_units WHERE id=:unit',{'unit':UNIT})==tenant,'Wrong beat visibility')
    require(scalar(c,'SELECT count(*) FROM public.virtual_signed_events')==receipt_count,'Wrong receipt visibility')
    q=dict(unit=OTHER_UNIT,other=OTHER_SET)
    for sql in (
        'SELECT count(*) FROM public.forest_units WHERE id=:unit',
        'SELECT count(*) FROM public.forest_context_grants WHERE unit_id=:unit',
        'SELECT count(*) FROM public.forest_asu_sets WHERE unit_id=:unit OR id=:other',
        'SELECT count(*) FROM public.forest_asu_set_grants WHERE unit_id=:unit OR set_id=:other',
    ):
        require(scalar(c,sql,q)==0,'Same-tenant scope disclosure')
    require(scalar(c,'SELECT count(*) FROM public.forest_asu_sets')==1,'Set scope not exclusive')
    denied=("SELECT * FROM public.lots", "UPDATE public.forest_context_grants SET active=false WHERE false",
            "UPDATE public.virtual_signed_events SET payload_hex='00' WHERE false", "TRUNCATE public.virtual_signed_events",
            "ALTER TABLE public.virtual_signed_events DISABLE ROW LEVEL SECURITY", "SET ROLE aranya_lab",
            'SET ROLE '+ROLES[1-ROLES.index(role)], 'CREATE TABLE public.aranya_forbidden(id integer)')
    for sql in denied:
        expect_sqlstate(c,sql,'42501')
    return 11+len(denied)


def api_checks(engine, index):
    from fastapi.testclient import TestClient
    from .auth import Principal,Role,issue_token
    from .department_read import make_department_read_app
    app=make_department_read_app(engine,simulation=True)
    def headers(i):
        return {'Authorization':'Bearer '+issue_token(Principal(USERS[i],TENANTS[i],Role.FOREST_FIELD),expires_minutes=5)}
    prefix='/api/v1/forest/units/'+UNIT
    with TestClient(app) as client:
        require(client.get('/health/ready').json()=={'status':'ready'},'Department read profile not ready')
        for path in ('/api/v1/lots','/api/v1/ai/understand','/docs','/openapi.json',prefix+'/observations',prefix+'/dossiers'):
            require(client.get(path,headers=headers(index)).status_code==404,'Unexpected route mounted')
            require(client.post(path,headers=headers(index),json={}).status_code==404,'Unexpected mutation route mounted')
        def get(suffix,i,status):
            r=client.get(prefix+suffix,headers=headers(i))
            require(r.status_code==status,'Restricted router status mismatch')
            return r.json()
        require(get('/context',index,200)['id']==UNIT,'Context unavailable')
        require(get('/asu-sets',index,200)['items'][0]['id']=='asu-01','Set unavailable')
        w=get('/equipment-workspace',index,200)
        require(len(w['items'])==1 and len(w['items'][0]['devices'])==(3 if index==0 else 0),'Device scope mismatch')
        require(not w['physical_activation_authorized'],'Unexpected activation')
        h=get('/device-health',index,200)
        require(sum(row['receipt_count'] for row in h['items'])==(6 if index==0 else 0),'Receipt scope mismatch')
        require(len(get('/asu-sets',index,200)['items'])==1,'Same-beat set scope leak')
        require(client.get('/api/v1/forest/units/'+OTHER_UNIT+'/context',headers=headers(index)).status_code==404,'Same-tenant beat disclosure')
        for suffix in ('/asu-sets','/equipment-workspace','/device-health'):
            response=client.get('/api/v1/forest/units/'+OTHER_UNIT+suffix,headers=headers(index))
            require(response.status_code==200 and response.json()['items']==[],'Same-tenant beat router disclosure')
        get('/context',1-index,404)
        for suffix in ('/asu-sets','/equipment-workspace','/device-health'):
            require(get(suffix,1-index,200)['items']==[],'Cross-tenant router disclosure')
        require(client.get(prefix+'/context').status_code==401,'Anonymous access not denied')
    return 28


def check_profile_denial(engine, restricted):
    from .department_read import check_read_profile
    read_engine=restricted.execution_options(postgresql_readonly=True)
    for statement,undo in (
        ('GRANT SELECT ON public.lots TO aranya_read_a','REVOKE SELECT ON public.lots FROM aranya_read_a'),
        ('GRANT UPDATE(active) ON public.forest_context_grants TO aranya_read_a','REVOKE UPDATE(active) ON public.forest_context_grants FROM aranya_read_a'),
        ('ALTER TABLE public.forest_units DISABLE ROW LEVEL SECURITY','ALTER TABLE public.forest_units ENABLE ROW LEVEL SECURITY'),
    ):
        with engine.begin() as c:
            identity(c)
            c.execute(text(statement))
        try:
            try:
                check_read_profile(read_engine)
            except RuntimeError:
                pass
            else:
                raise RuntimeError('Unsafe departmental profile accepted')
        finally:
            with engine.begin() as c:
                c.execute(text(undo))
        check_read_profile(read_engine)
    return 3


def probe(engine):
    from .department_read import check_read_profile
    try:
        check_read_profile(engine.execution_options(postgresql_readonly=True))
    except RuntimeError:
        pass
    else:
        raise RuntimeError('Privileged owner accepted as departmental runtime')
    profile_denials=1
    passwords={role:token_hex(32) for role in ROLES}
    try:
        setup(engine,passwords)
    except Exception:
        # Avoid printing a failed CREATE ROLE statement containing an ephemeral password.
        raise RuntimeError('Restricted login fixture setup failed') from None
    sql_checks=router_checks=0
    try:
        for i,(role,tenant) in enumerate(zip(ROLES,TENANTS)):
            restricted=create_engine(engine.url.set(username=role,password=passwords[role]),poolclass=NullPool,hide_parameters=True)
            try:
                with restricted.begin() as c:
                    sql_checks+=check_login(c,role,tenant,6 if i==0 else 0)
                router_checks+=api_checks(restricted,i)
                if i==0:
                    profile_denials+=check_profile_denial(engine,restricted)
            finally:
                restricted.dispose()
    finally:
        cleanup(engine)
    return {'restricted_login_sql_checks':sql_checks,'restricted_router_checks':router_checks,
            'department_profile_denials':profile_denials,'temporary_rls_tables':len(PREDICATES),'live_api_role_changed':False,'synthetic':True}


def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.environment=='test' and RUNTIME.simulation and engine.dialect.name=='postgresql','Disposable lab required')
    check_database(engine,managed=True)
    print(json.dumps(probe(engine),sort_keys=True))


if __name__=='__main__':main()
