"""Disposable PostgreSQL 16 task lifecycle and contention acceptance."""
from datetime import timedelta
import json
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from . import advisory_tasks as tasks
from .auth import Principal, Role
from .db_security_probe import identity, require, scalar, expect_sqlstate
from .lab_demo import ORG, UNIT, SET

REVIEWER = Principal('reviewer', ORG, Role.FOREST_SUPERVISOR)
TABLE = 'public.forest_advisory_task_events'


def call(c, fn, *args, run='acceptance'):
    return fn(c, REVIEWER, UNIT, SET, run, *args, simulation=True)


def reject(fn, kind):
    try:
        fn()
    except kind:
        return
    raise RuntimeError('Unexpected task transition accepted')


def contend(c, fn):
    c.exec_driver_sql("SET LOCAL lock_timeout='500ms'")
    sp = c.begin_nested()
    try:
        fn()
    except DBAPIError as exc:
        sp.rollback()
        require(getattr(exc.orig,'sqlstate',None)=='55P03','Unexpected contention rejection')
    else:
        sp.rollback()
        raise RuntimeError('Concurrent duplicate task transition accepted')


def run(engine):
    # Two actual connections and uncommitted conflicting inserts; no sleeps.
    with engine.connect().execution_options(isolation_level='REPEATABLE READ') as a, engine.connect().execution_options(isolation_level='REPEATABLE READ') as b:
        with a.begin():
            identity(a)
            require(scalar(a,'SELECT count(*) FROM '+TABLE)==0,'Unexpected task history')
            require(call(a,tasks.schedule)['state']=='QUEUED','Queue failed')
            with b.begin():
                identity(b)
                contend(b,lambda:call(b,tasks.schedule))
        with b.begin():
            require(call(b,tasks.schedule)['event_no']==1,'Queue replay duplicated')
        with a.begin():
            lease=call(a,tasks.claim)
            with b.begin():
                contend(b,lambda:call(b,tasks.claim))
        with b.begin():
            reject(lambda:call(b,tasks.claim),ValueError)
            reject(lambda:call(b,tasks.execute,'0'*64),PermissionError)
        with a.begin():
            result=call(a,tasks.execute,lease['lease_token'])
            require(result['state']=='COMPLETED' and not result['physical_activation_authorized'],'Completion failed')
            with b.begin():
                contend(b,lambda:call(b,tasks.execute,lease['lease_token']))
        with b.begin():
            reject(lambda:call(b,tasks.execute,lease['lease_token']),ValueError)
            require(call(b,tasks.schedule)['state']=='COMPLETED','Terminal state changed')
            require(scalar(b,'SELECT count(*) FROM '+TABLE)==3,'Duplicate task history')
            require(scalar(b,'SELECT count(*) FROM public.forest_advisory_runs')==1,'Receipt replay duplicated')
            require(scalar(b,'SELECT count(*) FROM '+TABLE+' t JOIN public.forest_advisory_runs r USING (organization_id,unit_id,set_id,actor_id,run,algorithm,source_sha256,report_sha256) WHERE t.state=\'COMPLETED\'')==1,'Receipt binding mismatch')
            for statement in ('UPDATE '+TABLE+' SET state=state','DELETE FROM '+TABLE,'TRUNCATE '+TABLE):
                expect_sqlstate(b,statement,'23514')
        # Simulate restart/lease expiry with a deterministic clock. All times
        # are controlled test values and never accepted from public requests.
        original=tasks._now
        clock=[original()]
        tasks._now=lambda:clock[0]
        try:
            with a.begin():
                call(a,tasks.schedule,run='task-expiry')
                first=call(a,tasks.claim,run='task-expiry')
            clock[0]+=timedelta(seconds=61)
            with b.begin():
                reject(lambda:call(b,tasks.execute,first['lease_token'],run='task-expiry'),ValueError)
                require(call(b,tasks.recover_expired,run='task-expiry')['state']=='RETRY_READY','Expiry recovery failed')
                second=call(b,tasks.claim,run='task-expiry')
                reject(lambda:call(b,tasks.fail,first['lease_token'],run='task-expiry'),PermissionError)
                require(call(b,tasks.fail,second['lease_token'],run='task-expiry')['state']=='RETRY_READY','Retry failed')
                call(b,tasks.claim,run='task-expiry')
            clock[0]+=timedelta(seconds=61)
            with a.begin():
                terminal=call(a,tasks.recover_expired,run='task-expiry')
                require(terminal['state']=='ESCALATED' and terminal['attempt']==3 and terminal['human_escalation_required'],'Escalation failed')
                reject(lambda:call(a,tasks.claim,run='task-expiry'),ValueError)
                require(scalar(a,'SELECT count(*) FROM '+TABLE)==10,'Task event inventory mismatch')
                require(scalar(a,'SELECT count(*) FROM public.forest_advisory_runs')==1,'Failed task produced receipt')
        finally:
            tasks._now=original
    return {'concurrent_transition_checks':3,'completed_tasks':1,'escalated_tasks':1,
            'task_events':10,'verified_receipts':1,'immutable_mutations_denied':3,
            'synthetic':True,'production_roles_changed':False}


def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test'
            and engine.dialect.name=='postgresql','Disposable native lab required')
    check_database(engine,managed=True)
    print(json.dumps(run(engine),sort_keys=True))


if __name__=='__main__':
    main()
