"""Disposable PostgreSQL proof of exact-receipt write mediation.

The owner-side trusted assembler verifies source evidence; a separate
attestation login and writer login demonstrate SQL privilege separation.
This is a fixed synthetic scope, not a production verifier or provisioner.
All writer inserts and probe revocations are rolled back or restored.
"""
import json
from secrets import token_hex
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

from .auth import Principal, Role
from .advisory_ledger import record_current_simulation
from .db_security_probe import identity, require, scalar, expect_sqlstate
from .schema_readiness import check_runtime_role
from .lab_demo import ORG, UNIT, SET

WRITER = 'aranya_advisory_writer_probe'
ATTESTER = 'aranya_advisory_attester_probe'
TABLE = 'forest_advisory_runs'
ATTEST = 'advisory_probe_attestations'
GATE = 'advisory_probe_current_authority'
RUN = 'advisory-proof'
FIELDS = ('organization_id','unit_id','set_id','actor_id','run','algorithm',
          'source_sha256','report_sha256','report_json','recorded_at','state')
INSERT = text('INSERT INTO public.'+TABLE+' ('+','.join(FIELDS)+') VALUES ('+
              ','.join(':'+k for k in FIELDS)+')')


def prepare(owner):
    # Use an intentionally empty, separate synthetic run so the committed
    # native receipt and its signed evidence remain untouched.
    with owner.connect().execution_options(isolation_level='REPEATABLE READ') as c:
        tx = c.begin()
        try:
            identity(c)
            result = record_current_simulation(c, Principal('reviewer',ORG,Role.FOREST_SUPERVISOR),
                UNIT,SET,RUN,simulation=True)
            require(result['inserted'],'Unexpected existing proof receipt')
            row = dict(c.execute(text('SELECT * FROM public.'+TABLE+' WHERE run=:run'),
                                 {'run':RUN}).mappings().one())
            require(json.loads(row['report_json'])['inventory']['receipt_count']==0,
                    'Expected empty synthetic run')
            return row
        finally:
            tx.rollback()


def install(owner,passwords):
    scope=f"organization_id='{ORG}' AND unit_id='{UNIT}' AND set_id='{SET}' AND actor_id='reviewer' AND run='{RUN}'"
    with owner.begin() as c:
        identity(c)
        require(scalar(c,"SELECT NOT relrowsecurity FROM pg_class WHERE oid='public.forest_advisory_runs'::regclass"),'Unexpected existing RLS')
        require(scalar(c,"SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename='forest_advisory_runs'")==0,'Unexpected existing policies')
        require(scalar(c,"SELECT to_regclass('public.advisory_probe_attestations') IS NULL"),'Attestation table exists')
        require(scalar(c,"SELECT to_regprocedure('public.advisory_probe_current_authority()') IS NULL"),'Authority routine exists')
        for role,password in passwords.items():
            require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:r',{'r':role})==0,'Probe role exists')
            c.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.exec_driver_sql(f'GRANT CONNECT ON DATABASE aranya_lab TO {role}')
            c.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {role}')
        c.exec_driver_sql(f'CREATE TABLE public.{ATTEST} (LIKE public.{TABLE} INCLUDING CONSTRAINTS INCLUDING INDEXES)')
        c.exec_driver_sql(f'REVOKE ALL ON public.{ATTEST} FROM PUBLIC')
        c.exec_driver_sql(f'ALTER TABLE public.{ATTEST} ENABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'GRANT SELECT ON public.{ATTEST} TO {WRITER},{ATTESTER}')
        c.exec_driver_sql(f'GRANT INSERT ON public.{ATTEST} TO {ATTESTER}')
        c.exec_driver_sql(f'CREATE POLICY probe_attestation_read ON public.{ATTEST} FOR SELECT TO {WRITER},{ATTESTER} USING ({scope})')
        c.exec_driver_sql(f'CREATE POLICY probe_attestation_insert ON public.{ATTEST} FOR INSERT TO {ATTESTER} WITH CHECK ({scope})')
        # Fixed lab-only scope, no caller parameters or dynamic SQL. Keep all
        # authority tables inaccessible to the restricted writer.
        c.exec_driver_sql(f"""CREATE FUNCTION public.{GATE}() RETURNS boolean
          LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
          SELECT EXISTS (
            SELECT 1 FROM public.forest_asu_set_grants g
            JOIN public.forest_asu_sets s ON (s.organization_id,s.unit_id,s.id)=(g.organization_id,g.unit_id,g.set_id)
            JOIN public.forest_context_grants x ON (x.organization_id,x.unit_id,x.user_id)=(g.organization_id,g.unit_id,g.user_id)
            JOIN public.forest_review_grants r ON (r.organization_id,r.unit_id,r.user_id)=(g.organization_id,g.unit_id,g.user_id)
            JOIN public.forest_spatial_grants p ON (p.organization_id,p.unit_id,p.user_id)=(g.organization_id,g.unit_id,g.user_id)
            JOIN public.forest_units f ON (f.organization_id,f.id)=(g.organization_id,g.unit_id)
            JOIN public.users u ON u.id=g.user_id AND u.organization_id=g.organization_id
            JOIN public.organizations o ON o.id=g.organization_id
            WHERE g.organization_id='{ORG}' AND g.unit_id='{UNIT}' AND g.set_id='{SET}'
              AND g.user_id='reviewer' AND u.role='FOREST_SUPERVISOR'
              AND o.org_type='FOREST_DEPARTMENT' AND g.active AND s.active AND x.active
              AND r.active AND p.active AND f.active AND u.active)
          $$""")
        c.exec_driver_sql(f'REVOKE ALL ON FUNCTION public.{GATE}() FROM PUBLIC')
        c.exec_driver_sql(f'GRANT EXECUTE ON FUNCTION public.{GATE}() TO {WRITER}')
        c.exec_driver_sql(f'ALTER TABLE public.{TABLE} ENABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'GRANT SELECT, INSERT ON public.{TABLE} TO {WRITER}')
        c.exec_driver_sql(f'CREATE POLICY probe_advisory_read ON public.{TABLE} FOR SELECT TO {WRITER} USING ({scope} AND public.{GATE}())')
        equal=' AND '.join(f'a.{k}={TABLE}.{k}' for k in FIELDS)
        c.exec_driver_sql(f"""CREATE POLICY probe_advisory_insert ON public.{TABLE}
          FOR INSERT TO {WRITER} WITH CHECK ({scope} AND public.{GATE}()
          AND EXISTS (SELECT 1 FROM public.{ATTEST} a WHERE {equal}))""")


def denied(c, row):
    sp=c.begin_nested()
    try:
        c.execute(INSERT,row)
    except DBAPIError as exc:
        sp.rollback()
        require(getattr(exc.orig,'sqlstate',None)=='42501','Unexpected mediation rejection')
    else:
        sp.rollback()
        raise RuntimeError('Unattested or revoked receipt accepted')


def cleanup(owner):
    with owner.begin() as c:
        identity(c)
        c.exec_driver_sql(f'DROP POLICY probe_advisory_insert ON public.{TABLE}')
        c.exec_driver_sql(f'DROP POLICY probe_advisory_read ON public.{TABLE}')
        c.exec_driver_sql(f'ALTER TABLE public.{TABLE} DISABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'DROP TABLE public.{ATTEST}')
        c.exec_driver_sql(f'DROP FUNCTION public.{GATE}()')
        for role in (WRITER,ATTESTER):
            c.exec_driver_sql(f'DROP OWNED BY {role}')
            c.exec_driver_sql(f'DROP ROLE {role}')


def run(owner):
    row=prepare(owner)
    passwords={r:token_hex(24) for r in (WRITER,ATTESTER)}
    install(owner,passwords)
    engines={r:create_engine(owner.url.set(username=r,password=passwords[r]),
              poolclass=NullPool,hide_parameters=True) for r in passwords}
    writer,attester=engines[WRITER],engines[ATTESTER]
    grant=text("UPDATE public.forest_spatial_grants SET active=:active WHERE organization_id=:org AND unit_id=:unit AND user_id='reviewer'")
    checks=0
    try:
        with writer.begin() as c:
            check_runtime_role(c)
            require(scalar(c,'SELECT current_user')==WRITER,'Wrong writer login')
            denied(c,row); checks+=1
            for statement in (f'INSERT INTO public.{ATTEST} SELECT * FROM public.{ATTEST} WHERE false',
                f'UPDATE public.{TABLE} SET state=state WHERE false',
                f'DELETE FROM public.{TABLE} WHERE false',f'TRUNCATE public.{TABLE}',
                'SELECT * FROM public.virtual_signed_events',
                'UPDATE public.forest_spatial_grants SET active=false WHERE false',
                'SET ROLE '+ATTESTER):
                expect_sqlstate(c,statement,'42501'); checks+=1
        with attester.begin() as c:
            check_runtime_role(c)
            require(scalar(c,'SELECT current_user')==ATTESTER,'Wrong attester login')
            c.execute(text('INSERT INTO public.'+ATTEST+' ('+','.join(FIELDS)+') VALUES ('+
                           ','.join(':'+k for k in FIELDS)+')'),row)
            expect_sqlstate(c,f'INSERT INTO public.{TABLE} SELECT * FROM public.{TABLE} WHERE false','42501')
            checks+=1
        with writer.connect() as c:
            tx=c.begin()
            try:
                for change in ({'report_sha256':'0'*64},{'source_sha256':'0'*64},
                               {'actor_id':'field'},{'run':'unapproved'},
                               {'recorded_at':'altered'},{'report_json':'{}'}):
                    denied(c,{**row,**change});checks+=1
                require(c.execute(INSERT,row).rowcount==1,'Exact attested insert failed')
                require(c.execute(text('SELECT report_sha256 FROM public.'+TABLE)).scalar_one()==row['report_sha256'],'Receipt scope mismatch')
                require(c.execute(text(str(INSERT)+' ON CONFLICT DO NOTHING'),row).rowcount==0,'Exact replay duplicated')
                checks+=3
            finally:
                tx.rollback()
        with owner.begin() as c:
            identity(c)
            require(c.execute(grant,dict(active=False,org=ORG,unit=UNIT)).rowcount==1,'Revocation failed')
        try:
            with writer.begin() as c:
                denied(c,row);checks+=1
        finally:
            with owner.begin() as c:
                identity(c)
                require(c.execute(grant,dict(active=True,org=ORG,unit=UNIT)).rowcount==1,'Restoration failed')
        return {'restricted_checks':checks,'exact_attestation_required':True,'synthetic':True,
                'owner_side_evidence_assembly':True,'independent_verifier_runtime':False,
                'writer_receipt_rolled_back':True,'production_roles_changed':False}
    finally:
        for engine in engines.values(): engine.dispose()
        cleanup(owner)


def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test'
            and engine.dialect.name=='postgresql','Disposable native lab required')
    check_database(engine,managed=True)
    try:
        result=run(engine)
    except Exception:
        raise RuntimeError('Restricted advisory mediation acceptance failed') from None
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    main()
