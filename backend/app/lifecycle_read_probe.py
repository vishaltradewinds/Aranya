"""Rollback-only PostgreSQL 16 proof for the populated wildfire lifecycle read projection.

No persistent role, policy, grant, schema or production login is installed.
The actual projection and authority SQL are reused; this is not an HTTP
runtime or a direct-login proof, nor a qualification of lifecycle writes.
"""
import json
from sqlalchemy import text
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .wildfire_lifecycle import _ROWS
from .wildfire_incident import _AUTHORITY
from .wildfire_response import _EXECUTOR

ORG='synthetic-lab'
UNIT='synthetic-beat'
ACTOR='recovery-science'
DECOY_ORG='synthetic-lifecycle-decoy'
DECOY_UNIT='lifecycle-decoy-beat'
ROLES=('aranya_lifecycle_read','aranya_lifecycle_other_unit','aranya_lifecycle_other_org')
LOCK_TABLES=('organizations','users','forest_units','forest_context_grants','forest_recovery_grants')
TABLES=LOCK_TABLES+('wildfire_observations','wildfire_review_decisions',
    'wildfire_synthetic_incidents','wildfire_synthetic_responses','wildfire_synthetic_executions',
    'wildfire_synthetic_closures','wildfire_synthetic_recovery')
LEDGERS=TABLES[len(LOCK_TABLES):]

def predicate(table,org,unit):
    if table not in TABLES or org not in (ORG,DECOY_ORG) or unit not in (UNIT,DECOY_UNIT):
        raise ValueError('Unexpected lifecycle fixture scope')
    tenant="'"+org+"'"
    beat="'"+unit+"'"
    if table=='organizations':
        return 'id='+tenant
    if table=='users':
        return "organization_id="+tenant+" AND id='"+ACTOR+"'"
    if table=='forest_units':
        return 'organization_id='+tenant+' AND id='+beat
    if table=='wildfire_review_decisions':
        return ('EXISTS (SELECT 1 FROM public.wildfire_observations w WHERE '
                'w.id=wildfire_review_decisions.observation_id AND w.organization_id='+tenant+
                ' AND w.unit_id='+beat+')')
    clause='organization_id='+tenant+' AND unit_id='+beat
    if table in ('forest_context_grants','forest_recovery_grants'):
        clause+=" AND user_id='"+ACTOR+"'"
    return clause

def probe(engine):
    checks=0
    with engine.connect() as c:
        tx=c.begin()
        try:
            identity(c)
            require(scalar(c,'SELECT count(*) FROM public.organizations')==1,'Original lab only')
            require(scalar(c,'SELECT count(*) FROM public.wildfire_synthetic_recovery')==1,'Populated recovery fixture required')
            for role in ROLES:
                require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:r',{'r':role})==0,'Role already exists')
            for table in TABLES:
                require(scalar(c,'SELECT NOT relrowsecurity FROM pg_class WHERE oid=to_regclass(:t)',{'t':'public.'+table}),'Existing RLS must not be replaced')
                require(scalar(c,"SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename=:t",{'t':table})==0,'Existing policy must not be replaced')
            c.execute(text("INSERT INTO public.organizations(id,name,org_type,created_at) VALUES (:org,'Lifecycle decoy','FOREST_DEPARTMENT',now())"),{'org':DECOY_ORG})
            for org,unit in ((ORG,DECOY_UNIT),(DECOY_ORG,UNIT)):
                c.execute(text("INSERT INTO public.forest_units(organization_id,id,name,kind,active) VALUES (:org,:unit,'Lifecycle decoy beat','BEAT',true)"),dict(org=org,unit=unit))
            for table in TABLES:
                c.execute(text(f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY'))
                if table in LOCK_TABLES:
                    c.execute(text(f'ALTER TABLE public.{table} ADD COLUMN lifecycle_probe_lock boolean NOT NULL DEFAULT false CHECK (lifecycle_probe_lock=false)'))
            for role,org,unit in zip(ROLES,(ORG,ORG,DECOY_ORG),(UNIT,DECOY_UNIT,UNIT)):
                c.execute(text(f'CREATE ROLE {role} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS'))
                c.execute(text(f'GRANT USAGE ON SCHEMA public TO {role}'))
                for table in TABLES:
                    clause=predicate(table,org,unit)
                    c.execute(text(f'GRANT SELECT ON public.{table} TO {role}'))
                    c.execute(text(f'CREATE POLICY {role}_read ON public.{table} FOR SELECT TO {role} USING ({clause})'))
                    if table in LOCK_TABLES:
                        c.execute(text(f'GRANT UPDATE(lifecycle_probe_lock) ON public.{table} TO {role}'))
                        c.execute(text(f'CREATE POLICY {role}_lock ON public.{table} FOR UPDATE TO {role} USING ({clause}) WITH CHECK ({clause})'))
            q=dict(org=ORG,unit=UNIT,actor=ACTOR,role='FOREST_SCIENCE',can_open=False,
                   can_assign=False,can_execute=False,can_close=False,can_assess=True)
            owner_rows=c.execute(text(_ROWS),q).mappings().all()
            require(len(owner_rows)==1 and owner_rows[0]['assessed_by']==ACTOR,'Unexpected owner fixture')
            for index,role in enumerate(ROLES):
                c.execute(text(f'SET LOCAL ROLE {role}'))
                require(scalar(c,'SELECT current_user')==role,'Restricted role mismatch')
                checks+=1
                require(scalar(c,'SELECT NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolcanlogin) FROM pg_roles WHERE rolname=current_user'),'Unsafe role flags')
                checks+=1
                permitted=index==0
                require(bool(c.execute(text(_EXECUTOR+' FOR SHARE OF g,u,f,o'),q).first())==permitted,'Context lock isolation failed')
                checks+=1
                require(bool(c.execute(text(_AUTHORITY.replace('forest_incident_grants','forest_recovery_grants')+' FOR SHARE OF a,g,f,o,u'),q).first())==permitted,'Assessment grant lock isolation failed')
                checks+=1
                rows=c.execute(text(_ROWS),q).mappings().all()
                require(rows==(owner_rows if permitted else []),'Projection isolation failed')
                checks+=1
                for table in LEDGERS:
                    found=scalar(c,f'SELECT count(*) FROM public.{table}')
                    require(found>0 if permitted else found==0,'Ledger visibility mismatch')
                    checks+=1
                    for statement in (f'DELETE FROM public.{table} WHERE false',
                                      f'INSERT INTO public.{table} SELECT * FROM public.{table} WHERE false',
                                      f'TRUNCATE public.{table}',
                                      f'ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY'):
                        expect_sqlstate(c,statement,'42501')
                        checks+=1
                for statement in ("UPDATE public.forest_recovery_grants SET active=false WHERE false",
                                  "UPDATE public.forest_context_grants SET active=false WHERE false",
                                  "UPDATE public.users SET role='FOREST_SUPERVISOR' WHERE false",
                                  "UPDATE public.wildfire_synthetic_recovery SET note=note WHERE false",
                                  "SELECT * FROM public.virtual_signed_events"):
                    expect_sqlstate(c,statement,'42501')
                    checks+=1
                c.execute(text('RESET ROLE'))
            # Revocation within rollback-only fixture; actual locked authorization
            # SQL must deny the same stale identity after the grant changes.
            c.execute(text("UPDATE public.forest_recovery_grants SET active=false WHERE organization_id=:org AND unit_id=:unit AND user_id=:actor"),q)
            c.execute(text(f'SET LOCAL ROLE {ROLES[0]}'))
            require(c.execute(text(_AUTHORITY.replace('forest_incident_grants','forest_recovery_grants')+' FOR SHARE OF a,g,f,o,u'),q).first() is None,'Revoked assessment grant remained eligible')
            checks+=1
            c.execute(text('RESET ROLE'))
        finally:
            tx.rollback()
    with engine.connect() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM public.organizations')==1,'Decoy organization retained')
        require(scalar(c,'SELECT count(*) FROM public.wildfire_synthetic_recovery')==1,'Recovery source altered')
        for role in ROLES:
            require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:r',{'r':role})==0,'Role retained')
            checks+=1
        for table in TABLES:
            require(scalar(c,'SELECT NOT relrowsecurity FROM pg_class WHERE oid=to_regclass(:t)',{'t':'public.'+table}),'RLS retained')
            require(scalar(c,"SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name=:t AND column_name='lifecycle_probe_lock'",{'t':table})==0,'Probe marker retained')
            checks+=2
        checks+=2
    return checks

def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test' and engine.dialect.name=='postgresql','Disposable lifecycle lab required')
    print(json.dumps(dict(lifecycle_restricted_read_checks=probe(engine),direct_login_verified=False,
                          production_rls_installed=False,write_mediation_verified=False),sort_keys=True))

if __name__=='__main__':main()
