"""Disposable transaction tests; SQLite is not PostgreSQL privilege evidence."""
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from app.commercial_identity_lifecycle import Action, Request
from app.commercial_identity_transaction_lab import execute_lab_transition


@pytest.fixture
def lab():
    engine = create_engine("sqlite:///:memory:")
    with engine.connect() as c:
        for sql in (
            "CREATE TABLE organizations (id TEXT PRIMARY KEY, org_type TEXT)",
            "CREATE TABLE users (id TEXT PRIMARY KEY, organization_id TEXT, active INTEGER, role TEXT)",
            "CREATE TABLE lab_identity_authorities (user_id TEXT PRIMARY KEY, organization_id TEXT, active INTEGER, authority_ref TEXT)",
            "CREATE TABLE lab_identity_versions (user_id TEXT PRIMARY KEY, version INTEGER)",
            "CREATE TABLE lab_identity_approvals (request_id TEXT PRIMARY KEY, request_digest TEXT, approver_id TEXT, consumed INTEGER)",
            "CREATE TABLE lab_identity_receipts (request_id TEXT PRIMARY KEY, request_digest TEXT, target_id TEXT, initiator_id TEXT, approver_id TEXT, version INTEGER)",
            "INSERT INTO organizations VALUES ('org','COMMERCIAL')",
            "INSERT INTO users VALUES ('a','org',1,'ADMIN'),('b','org',1,'ADMIN'),('target','org',1,'PRODUCER')",
            "INSERT INTO lab_identity_authorities VALUES ('a','org',1,'authority'),('b','org',1,'authority')",
            "INSERT INTO lab_identity_versions VALUES ('target',3)",
        ):
            c.exec_driver_sql(sql)
        request = Request("r","org","target","a",Action.REVOKE,3,200,"authority")
        c.execute(text("INSERT INTO lab_identity_approvals VALUES ('r',:digest,'b',0)"),
                  {"digest": request.digest()})
        c.commit()
        yield c, request
    engine.dispose()


def state(c):
    return tuple(c.exec_driver_sql("""SELECT
        (SELECT active FROM users WHERE id='target'),
        (SELECT version FROM lab_identity_versions WHERE user_id='target'),
        (SELECT consumed FROM lab_identity_approvals WHERE request_id='r'),
        (SELECT count(*) FROM lab_identity_receipts)""").one())


def test_commit_and_replay(lab):
    c,r = lab
    c.exec_driver_sql("BEGIN IMMEDIATE")
    receipt = execute_lab_transition(c,r,now=100)
    assert receipt["lab_mutation_recorded"] and not receipt["production_authorized"]
    assert state(c) == (0,4,1,1)
    c.commit()
    c.exec_driver_sql("BEGIN IMMEDIATE")
    with pytest.raises(ValueError):
        execute_lab_transition(c,r,now=100)
    assert state(c) == (0,4,1,1)
    c.rollback()


def test_outer_rollback(lab):
    c,r = lab
    c.exec_driver_sql("BEGIN IMMEDIATE")
    execute_lab_transition(c,r,now=100)
    c.rollback()
    assert state(c) == (1,3,0,0)


@pytest.mark.parametrize("sql",[
    "UPDATE users SET active=0 WHERE id='b'",
    "UPDATE lab_identity_authorities SET active=0 WHERE user_id='a'",
    "UPDATE lab_identity_approvals SET request_digest='forged'",
    "UPDATE lab_identity_approvals SET approver_id='a'",
])
def test_current_authority_rechecked(lab,sql):
    c,r = lab
    c.exec_driver_sql("BEGIN IMMEDIATE")
    c.exec_driver_sql(sql)
    with pytest.raises(ValueError):
        execute_lab_transition(c,r,now=100)
    assert state(c) == (1,3,0,0)
    c.rollback()


def test_receipt_failure_rolls_back_savepoint(lab):
    c,r = lab
    c.exec_driver_sql("BEGIN IMMEDIATE")
    c.exec_driver_sql("CREATE TRIGGER reject_receipt BEFORE INSERT ON lab_identity_receipts BEGIN SELECT RAISE(ABORT,'test failure'); END")
    with pytest.raises(IntegrityError):
        execute_lab_transition(c,r,now=100)
    assert state(c) == (1,3,0,0)
    c.rollback()


def test_no_real_transaction_denied(lab):
    c,r = lab
    with pytest.raises(RuntimeError):
        execute_lab_transition(c,r,now=100)
