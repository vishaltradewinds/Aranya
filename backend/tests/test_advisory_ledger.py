"""SQLite transaction and authority acceptance for the internal ledger."""
import os
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
os.environ.setdefault('ARANYA_JWT_SECRET', 'isolated-advisory-ledger-test-key-0123456789')
from app.auth import Principal, Role
from app.advisory_ledger import record_verified_simulation
from test_asu01_integration import system
from test_set_bound_telemetry import multi, migrate
from test_spatial_assessment import lab, get

REVIEWER = Principal('reviewer', 'org', Role.FOREST_SUPERVISOR)


@pytest.fixture
def ledger(lab):
    engine, client, headers, _ = lab
    migrate(engine, '0017_advisory_runs')
    response = get(client, headers)
    assert response.status_code == 200, response.text
    return engine, response.json()['evidence']


def record(c, evidence, principal=REVIEWER, set_id='a', simulation=True):
    return record_verified_simulation(c, principal, 'beat', set_id,
                                      'assessment', evidence, simulation=simulation)


def count(engine):
    with engine.connect() as c:
        return c.execute(text('SELECT count(*) FROM forest_advisory_runs')).scalar_one()


def test_idempotent_verified_receipt_and_immutable_history(ledger):
    engine, evidence = ledger
    with engine.begin() as c:
        c.exec_driver_sql('BEGIN IMMEDIATE')
        first = record(c, evidence)
        replay = record(c, evidence)
        assert first['inserted'] is True and replay['inserted'] is False
        assert {**first, 'inserted': False} == replay
        assert first['state'] == 'VERIFIED_SIMULATION'
        assert not first['operational_incident'] and not first['physical_activation_authorized']
    assert count(engine) == 1
    for sql in ("UPDATE forest_advisory_runs SET state=state", "DELETE FROM forest_advisory_runs"):
        with pytest.raises(IntegrityError):
            with engine.begin() as c:
                c.execute(text(sql))
    assert count(engine) == 1


def test_transaction_rollback_leaves_no_receipt(ledger):
    engine, evidence = ledger
    with pytest.raises(RuntimeError, match='abort fixture'):
        with engine.begin() as c:
            c.exec_driver_sql('BEGIN IMMEDIATE')
            assert record(c, evidence)['inserted']
            raise RuntimeError('abort fixture')
    assert count(engine) == 0


@pytest.mark.parametrize('principal,set_id,simulation', [
    (REVIEWER,'b',True), (REVIEWER,'a',False),
    (Principal('reviewer','wrong',Role.FOREST_SUPERVISOR),'a',True),
    (Principal('reviewer','org',Role.ADMIN),'a',True),
    (Principal('reviewer','org',Role.FOREST_FIELD),'a',True),
])
def test_wrong_scope_or_authority_denied(ledger,principal,set_id,simulation):
    engine,evidence=ledger
    with pytest.raises(PermissionError):
        with engine.begin() as c:
            c.exec_driver_sql('BEGIN IMMEDIATE')
            record(c,evidence,principal,set_id,simulation)
    assert count(engine)==0


@pytest.mark.parametrize('table', ['forest_asu_set_grants','forest_context_grants',
                                  'forest_review_grants','forest_spatial_grants'])
def test_revocation_denies_even_replay(ledger,table):
    engine,evidence=ledger
    with engine.begin() as c:
        c.exec_driver_sql('BEGIN IMMEDIATE')
        record(c,evidence)
        c.execute(text(f"UPDATE {table} SET active=false WHERE user_id='reviewer'"))
    with pytest.raises(PermissionError):
        with engine.begin() as c:
            c.exec_driver_sql('BEGIN IMMEDIATE')
            record(c,evidence)
    assert count(engine)==1


def test_unverified_result_does_not_create_receipt(ledger):
    engine,evidence=ledger
    with pytest.raises(ValueError):
        with engine.begin() as c:
            c.exec_driver_sql('BEGIN IMMEDIATE')
            record(c,evidence+[evidence[0]])
    assert count(engine)==0


def test_authoritative_entrypoint_matches_scoped_assessment(ledger):
    from app.advisory_ledger import record_current_simulation
    from app.evidence_evaluation import evaluate
    engine,evidence=ledger
    with engine.begin() as c:
        c.exec_driver_sql('BEGIN IMMEDIATE')
        result=record_current_simulation(c,REVIEWER,'beat','a','assessment',simulation=True)
        assert result['source_sha256']==evaluate(evidence)['source_manifest_sha256']
        assert result['inserted']
        assert not record_current_simulation(c,REVIEWER,'beat','a','assessment',simulation=True)['inserted']
    assert count(engine)==1
