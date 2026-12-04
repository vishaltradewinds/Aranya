"""PostgreSQL 16 acceptance, restricted to the disposable integrated lab."""
import json
from sqlalchemy import text
from .auth import Principal, Role
from .advisory_ledger import record_current_simulation
from .db_security_probe import identity, require, scalar, expect_sqlstate
from .lab_demo import ORG, UNIT, SET

ROLE = 'aranya_advisory_denied_probe'
REVIEWER = Principal('reviewer', ORG, Role.FOREST_SUPERVISOR)


def record(c):
    return record_current_simulation(c, REVIEWER, UNIT, SET, 'acceptance', simulation=True)


def run(engine):
    with engine.connect().execution_options(isolation_level='REPEATABLE READ') as c:
        tx = c.begin()
        try:
            identity(c)
            require(scalar(c,'SELECT count(*) FROM public.forest_advisory_runs')==0,'Ledger fixture must be empty')
            require(record(c)['inserted'],'Rollback fixture insert failed')
        finally:
            tx.rollback()
        with c.begin():
            require(scalar(c,'SELECT count(*) FROM public.forest_advisory_runs')==0,'Rollback did not remove receipt')
            first = record(c)
            require(first['inserted'] and first['state']=='VERIFIED_SIMULATION','Verified receipt missing')
            require(not first['operational_incident'] and not first['physical_activation_authorized'],'Unexpected authority')
        with c.begin():
            replay = record(c)
            require(replay == {**first,'inserted':False},'Committed replay changed')
            require(scalar(c,'SELECT count(*) FROM public.forest_advisory_runs')==1,'Unexpected receipt count')
            require(scalar(c,"SELECT encode(sha256(convert_to(report_json,'UTF8')),'hex')=report_sha256 FROM public.forest_advisory_runs"),'Stored report digest mismatch')
            for statement in ('UPDATE public.forest_advisory_runs SET state=state',
                              'DELETE FROM public.forest_advisory_runs',
                              'TRUNCATE public.forest_advisory_runs, public.forest_advisory_task_events'):
                expect_sqlstate(c,statement,'23514')
            # A lone parent truncate is independently prohibited by the new FK.
            expect_sqlstate(c,'TRUNCATE public.forest_advisory_runs','0A000')
        tx=c.begin()
        try:
            identity(c)
            c.execute(text("UPDATE public.forest_spatial_grants SET active=false WHERE organization_id=:org AND unit_id=:unit AND user_id='reviewer'"),dict(org=ORG,unit=UNIT))
            from fastapi import HTTPException
            try:
                record(c)
            except (PermissionError, HTTPException) as exc:
                require(isinstance(exc,PermissionError) or exc.status_code==404,'Unexpected revocation response')
            else:
                raise RuntimeError('Revoked identity retained advisory access')
        finally:
            tx.rollback()
        tx=c.begin()
        try:
            identity(c)
            require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:role',{'role':ROLE})==0,'Probe role exists')
            c.exec_driver_sql(f'CREATE ROLE {ROLE} NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEROLE NOCREATEDB NOINHERIT')
            c.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {ROLE}')
            c.exec_driver_sql(f'SET LOCAL ROLE {ROLE}')
            for statement in ('SELECT * FROM public.forest_advisory_runs',
                              'INSERT INTO public.forest_advisory_runs SELECT * FROM public.forest_advisory_runs WHERE false',
                              'UPDATE public.forest_advisory_runs SET state=state WHERE false',
                              'DELETE FROM public.forest_advisory_runs WHERE false',
                              'TRUNCATE public.forest_advisory_runs'):
                expect_sqlstate(c,statement,'42501')
        finally:
            tx.rollback()
        with c.begin():
            identity(c)
            require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:role',{'role':ROLE})==0,'Probe role cleanup failed')
            require(scalar(c,'SELECT count(*) FROM public.forest_advisory_runs')==1,'Receipt history changed')
            require(record(c)=={**first,'inserted':False},'Revocation rollback changed evidence')
    return {'committed_receipts':1,'replay_preserved':True,'rollback_verified':True,
            'blocked_owner_mutations':4,'default_deny_sql_checks':5,
            'revocation_verified':True,'restricted_write_mediation_installed':False,'synthetic':True}


def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test'
            and engine.dialect.name=='postgresql','Disposable native lab required')
    check_database(engine,managed=True)
    print(json.dumps(run(engine),sort_keys=True))


if __name__=='__main__':
    main()
