"""Persistent simulation task lifecycle regression tests."""
import os
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

os.environ.setdefault('ARANYA_JWT_SECRET','isolated-advisory-task-test-key-0123456789')
from app import advisory_tasks as tasks
from app.auth import Principal, Role
from test_asu01_integration import system
from test_set_bound_telemetry import multi, migrate
from test_spatial_assessment import lab, get
from test_advisory_ledger import ledger, REVIEWER

SCOPE=(REVIEWER,'beat','a','assessment')


@pytest.fixture
def task_db(ledger,monkeypatch):
    engine,_=ledger
    migrate(engine,'0018_advisory_tasks')
    clock=[datetime(2026,1,1,tzinfo=timezone.utc)]
    monkeypatch.setattr(tasks,'_now',lambda:clock[0])
    return engine,clock


def call(engine,fn,*args,scope=SCOPE,simulation=True):
    with engine.begin() as c:
        c.exec_driver_sql('BEGIN IMMEDIATE')
        return fn(c,*scope,*args,simulation=simulation)


def test_atomic_verified_completion_and_replay(task_db):
    engine,_=task_db
    queued=call(engine,tasks.schedule)
    assert queued['state']=='QUEUED' and queued['event_no']==1
    assert call(engine,tasks.schedule)==queued
    lease=call(engine,tasks.claim)
    assert lease['attempt']==1 and lease['state']=='RUNNING'
    with pytest.raises(ValueError):
        call(engine,tasks.claim)
    with pytest.raises(PermissionError):
        call(engine,tasks.execute,'0'*64)
    completed=call(engine,tasks.execute,lease['lease_token'])
    assert completed['state']=='COMPLETED' and not completed['operational_incident']
    assert not completed['physical_activation_authorized']
    assert call(engine,tasks.schedule)['state']=='COMPLETED'
    with pytest.raises(ValueError):
        call(engine,tasks.claim)
    with engine.connect() as c:
        row=c.execute(text("SELECT source_sha256,report_sha256 FROM forest_advisory_runs")).one()
        assert tuple(row)==(completed['source_sha256'],completed['report_sha256'])
        events=c.execute(text("SELECT state FROM forest_advisory_task_events ORDER BY event_no")).scalars().all()
        assert events==['QUEUED','RUNNING','COMPLETED']
        stored=c.execute(text("SELECT lease_sha256 FROM forest_advisory_task_events WHERE state='RUNNING'")).scalar_one()
        assert stored!=lease['lease_token']


def test_expiry_recovery_attempt_bound_and_escalation(task_db):
    engine,clock=task_db
    call(engine,tasks.schedule)
    first=call(engine,tasks.claim)
    with pytest.raises(ValueError):
        call(engine,tasks.recover_expired)
    clock[0]+=timedelta(seconds=61)
    with pytest.raises(ValueError):
        call(engine,tasks.execute,first['lease_token'])
    assert call(engine,tasks.recover_expired)['state']=='RETRY_READY'
    second=call(engine,tasks.claim)
    with pytest.raises(PermissionError):
        call(engine,tasks.fail,first['lease_token'])
    assert call(engine,tasks.fail,second['lease_token'])['state']=='RETRY_READY'
    third=call(engine,tasks.claim)
    clock[0]+=timedelta(seconds=61)
    result=call(engine,tasks.recover_expired)
    assert result['state']=='ESCALATED' and result['human_escalation_required']
    assert result['attempt']==3 and result['event_no']==7
    with pytest.raises(ValueError):
        call(engine,tasks.claim)
    with engine.connect() as c:
        assert c.execute(text('SELECT count(*) FROM forest_advisory_runs')).scalar_one()==0


def test_completion_rollback_on_expired_lease(task_db,monkeypatch):
    engine,clock=task_db
    call(engine,tasks.schedule)
    lease=call(engine,tasks.claim)
    original=tasks.record_current_simulation
    def late(*args,**kwargs):
        receipt=original(*args,**kwargs)
        clock[0]+=timedelta(seconds=61)
        return receipt
    monkeypatch.setattr(tasks,'record_current_simulation',late)
    # Catch inside transaction, then commit: the nested rollback must still
    # remove the newly written receipt.
    with engine.begin() as c:
        c.exec_driver_sql('BEGIN IMMEDIATE')
        with pytest.raises(ValueError,match='expired'):
            tasks.execute(c,*SCOPE,lease['lease_token'],simulation=True)
    with engine.connect() as c:
        assert c.execute(text('SELECT count(*) FROM forest_advisory_runs')).scalar_one()==0
        assert c.execute(text('SELECT count(*) FROM forest_advisory_task_events')).scalar_one()==2


@pytest.mark.parametrize('scope,simulation',[
    ((REVIEWER,'beat','b','assessment'),True),
    ((Principal('reviewer','wrong',Role.FOREST_SUPERVISOR),'beat','a','assessment'),True),
    ((Principal('reviewer','org',Role.ADMIN),'beat','a','assessment'),True),
    (SCOPE,False),
])
def test_scope_denied(task_db,scope,simulation):
    engine,_=task_db
    with pytest.raises(PermissionError):
        call(engine,tasks.schedule,scope=scope,simulation=simulation)


def test_revocation_and_history_protection(task_db):
    engine,_=task_db
    call(engine,tasks.schedule)
    lease=call(engine,tasks.claim)
    with engine.begin() as c:
        c.execute(text("UPDATE forest_spatial_grants SET active=false WHERE user_id='reviewer'"))
    with pytest.raises(PermissionError):
        call(engine,tasks.execute,lease['lease_token'])
    for sql in ('UPDATE forest_advisory_task_events SET state=state',
                'DELETE FROM forest_advisory_task_events'):
        with pytest.raises(IntegrityError):
            with engine.begin() as c:
                c.execute(text(sql))
    with engine.connect() as c:
        assert c.execute(text('SELECT count(*) FROM forest_advisory_task_events')).scalar_one()==2
