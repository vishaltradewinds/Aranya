"""Disposable enrollment transaction acceptance."""
import pytest
from sqlalchemy import create_engine,text
from sqlalchemy.exc import IntegrityError
from app.commercial_identity_invitation import Invitation
from app.commercial_identity_transaction_lab import execute_lab_enrollment


@pytest.fixture
def lab():
    engine=create_engine("sqlite:///:memory:")
    invitation=Invitation("i","org","new","a","PRODUCER","a"*64,"authority",200)
    with engine.connect() as c:
        for sql in (
            "CREATE TABLE organizations (id TEXT PRIMARY KEY, org_type TEXT)",
            "CREATE TABLE users (id TEXT PRIMARY KEY, organization_id TEXT NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL, active INTEGER NOT NULL, created_at TEXT NOT NULL)",
            "CREATE TABLE lab_identity_authorities (user_id TEXT PRIMARY KEY, organization_id TEXT, active INTEGER, authority_ref TEXT)",
            "CREATE TABLE lab_identity_versions (user_id TEXT PRIMARY KEY, version INTEGER NOT NULL)",
            "CREATE TABLE lab_identity_org_status (org TEXT PRIMARY KEY, active INTEGER NOT NULL)",
            "CREATE TABLE lab_identity_bindings (binding TEXT PRIMARY KEY, user_id TEXT UNIQUE NOT NULL)",
            "CREATE TABLE lab_identity_invitations (invitation_id TEXT PRIMARY KEY, digest TEXT NOT NULL, approver_id TEXT NOT NULL, consumed INTEGER NOT NULL)",
            "CREATE TABLE lab_identity_proofs (invitation_id TEXT PRIMARY KEY, target_id TEXT, binding TEXT, verified INTEGER)",
            "CREATE TABLE lab_identity_enrollment_receipts (invitation_id TEXT PRIMARY KEY, digest TEXT, target_id TEXT, approver_id TEXT)",
            "INSERT INTO organizations VALUES ('org','COMMERCIAL')",
            "INSERT INTO users VALUES ('a','org','A','ADMIN',1,'lab'),('b','org','B','ADMIN',1,'lab')",
            "INSERT INTO lab_identity_authorities VALUES ('a','org',1,'authority'),('b','org',1,'authority')",
            "INSERT INTO lab_identity_org_status VALUES ('org',1)",
        ):
            c.exec_driver_sql(sql)
        c.execute(text("INSERT INTO lab_identity_invitations VALUES ('i',:digest,'b',0)"),{"digest":invitation.digest()})
        c.execute(text("INSERT INTO lab_identity_proofs VALUES ('i','new',:binding,1)"),{"binding":invitation.identity_binding})
        c.commit()
        yield c,invitation
    engine.dispose()


def state(c):
    return tuple(c.exec_driver_sql("""SELECT
      (SELECT count(*) FROM users WHERE id='new'),
      (SELECT count(*) FROM lab_identity_versions WHERE user_id='new'),
      (SELECT count(*) FROM lab_identity_bindings WHERE user_id='new'),
      (SELECT consumed FROM lab_identity_invitations WHERE invitation_id='i'),
      (SELECT count(*) FROM lab_identity_enrollment_receipts)""").one())


def test_enrollment_commit_and_replay(lab):
    c,i=lab
    c.exec_driver_sql("BEGIN IMMEDIATE")
    plan=execute_lab_enrollment(c,i,now=100)
    assert plan["lab_enrollment_recorded"] and not plan["production_authorized"]
    assert state(c)==(1,1,1,1,1)
    assert tuple(c.exec_driver_sql("SELECT active,role FROM users WHERE id='new'").one())==(0,"PRODUCER")
    assert c.exec_driver_sql("SELECT version FROM lab_identity_versions WHERE user_id='new'").scalar_one()==0
    c.commit()
    c.exec_driver_sql("BEGIN IMMEDIATE")
    with pytest.raises(ValueError):
        execute_lab_enrollment(c,i,now=100)
    assert state(c)==(1,1,1,1,1)
    c.rollback()


def test_outer_rollback(lab):
    c,i=lab
    c.exec_driver_sql("BEGIN IMMEDIATE")
    execute_lab_enrollment(c,i,now=100)
    c.rollback()
    assert state(c)==(0,0,0,0,0)


@pytest.mark.parametrize("sql",[
    "UPDATE lab_identity_proofs SET verified=0",
    "UPDATE lab_identity_proofs SET target_id='other'",
    "UPDATE users SET active=0 WHERE id='b'",
    "UPDATE lab_identity_authorities SET active=0 WHERE user_id='a'",
    "UPDATE lab_identity_org_status SET active=0",
    "UPDATE lab_identity_invitations SET digest='forged'",
    "UPDATE lab_identity_invitations SET approver_id='a'",
    "INSERT INTO lab_identity_bindings SELECT binding,'a' FROM lab_identity_proofs",
])
def test_denied_without_partial_write(lab,sql):
    c,i=lab
    c.exec_driver_sql("BEGIN IMMEDIATE")
    c.exec_driver_sql(sql)
    assert state(c)==(0,0,0,0,0)
    with pytest.raises(ValueError):
        execute_lab_enrollment(c,i,now=100)
    assert state(c)==(0,0,0,0,0)
    c.rollback()


def test_receipt_failure_rolls_back(lab):
    c,i=lab
    c.exec_driver_sql("BEGIN IMMEDIATE")
    c.exec_driver_sql("CREATE TRIGGER reject_receipt BEFORE INSERT ON lab_identity_enrollment_receipts BEGIN SELECT RAISE(ABORT,'test'); END")
    with pytest.raises(IntegrityError):
        execute_lab_enrollment(c,i,now=100)
    assert state(c)==(0,0,0,0,0)
    c.rollback()


def test_requires_real_transaction(lab):
    c,i=lab
    with pytest.raises(RuntimeError):
        execute_lab_enrollment(c,i,now=100)
