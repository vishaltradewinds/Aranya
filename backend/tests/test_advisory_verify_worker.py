"""Actual child-process acceptance and fail-closed persistence regressions."""
import os
import subprocess
import pytest
from sqlalchemy import text

os.environ.setdefault('ARANYA_JWT_SECRET','isolated-verifier-test-key-0123456789')
from app import advisory_ledger as module
from app.evidence_evaluation import evaluate
from test_asu01_integration import system
from test_set_bound_telemetry import multi
from test_spatial_assessment import lab
from test_advisory_ledger import ledger, record, count
from test_evidence_evaluation import sample


@pytest.mark.parametrize('rows',[[],sample()])
def test_real_child_process_accepts_canonical_report(rows):
    module.verify_in_subprocess(rows,evaluate(rows))


@pytest.mark.parametrize('change',['extra','worker_digest','numeric_type','authority','source'])
def test_real_child_process_rejects_tampering(change):
    rows=sample()
    report=evaluate(rows)
    if change=='extra':report['unapproved_action']='execute'
    elif change=='worker_digest':report['orchestration']['worker_output_sha256']['quality']='0'*64
    elif change=='numeric_type':report['inventory']['inactive_receipt_count']=True
    elif change=='authority':report['physical_activation_authorized']=True
    else:rows[0]['sequence']=999
    with pytest.raises(ValueError,match='Independent verifier'):
        module.verify_in_subprocess(rows,report)


def test_child_environment_and_timeout(monkeypatch):
    def blocked(args,**kwargs):
        assert args[1:3]==['-I','-B']
        assert kwargs['env']=={}
        assert kwargs['timeout']==5
        assert kwargs['stderr']==subprocess.DEVNULL
        raise subprocess.TimeoutExpired(args,5)
    monkeypatch.setattr(module.subprocess,'run',blocked)
    with pytest.raises(ValueError,match='Independent verifier'):
        module.verify_in_subprocess([],evaluate([]))


def test_failed_child_never_persists_receipt(ledger,monkeypatch):
    engine,evidence=ledger
    def unavailable(*args):
        raise ValueError('Independent verifier unavailable')
    monkeypatch.setattr(module,'verify_in_subprocess',unavailable)
    with engine.begin() as c:
        c.exec_driver_sql('BEGIN IMMEDIATE')
        with pytest.raises(ValueError,match='Independent verifier'):
            record(c,evidence)
    assert count(engine)==0
