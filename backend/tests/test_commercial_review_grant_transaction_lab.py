"""Synthetic transaction qualification, no production data or grants."""
from dataclasses import replace
import pytest
from sqlalchemy import create_engine,text
from app.commercial_review_grant_lifecycle import GrantRequest,Grant,Action
from app.commercial_review_grant_transaction_lab import execute

@pytest.fixture
def db():
    engine=create_engine("sqlite:///:memory:")
    with engine.connect() as c:
        c.exec_driver_sql("BEGIN")
        for ddl in (
          "CREATE TABLE organizations(id text PRIMARY KEY,org_type text)",
          "CREATE TABLE users(id text PRIMARY KEY,organization_id text,role text,active boolean)",
          "CREATE TABLE work_tasks(id text PRIMARY KEY,journey_id text)",
          "CREATE TABLE journeys(id text PRIMARY KEY,stakeholder_id text)",
          "CREATE TABLE commercial_journey_scope(journey_id text PRIMARY KEY,owner_id text,organization_id text)",
          "CREATE TABLE commercial_task_review_grants(task_id text,reviewer_id text,reviewer_org_id text,active boolean,authority_ref text,PRIMARY KEY(task_id,reviewer_id))",
          "CREATE TABLE commercial_outcome_reviews(id text PRIMARY KEY,authority_ref text)",
          "CREATE TABLE lab_review_grant_versions(task_id text,reviewer_id text,version int,PRIMARY KEY(task_id,reviewer_id))",
          "CREATE TABLE lab_review_grant_authorities(user_id text,organization_id text,task_id text,action text,authority_ref text,active boolean,valid_from int,valid_until int)",
          "CREATE TABLE lab_review_grant_approvals(request_id text PRIMARY KEY,digest text,approver_id text,consumed boolean)",
          "CREATE TABLE lab_review_grant_receipts(request_id text PRIMARY KEY,digest text,before_digest text,after_digest text,version int,initiator text,approver text)",
        ):c.exec_driver_sql(ddl)
        c.exec_driver_sql("INSERT INTO organizations VALUES ('a','COMMERCIAL'),('b','COMMERCIAL')")
        c.exec_driver_sql("INSERT INTO users VALUES ('owner','a','PRODUCER',1),('reviewer','b','COMPLIANCE',1),('admin-a','a','ADMIN',1),('admin-b','b','ADMIN',1)")
        c.exec_driver_sql("INSERT INTO work_tasks VALUES ('t','j')")
        c.exec_driver_sql("INSERT INTO journeys VALUES ('j','owner')")
        c.exec_driver_sql("INSERT INTO commercial_journey_scope VALUES ('j','owner','a')")
        for action in ("ISSUE","REVOKE"):
            for actor,org in (("admin-a","a"),("admin-b","b")):
                c.execute(text("INSERT INTO lab_review_grant_authorities VALUES (:a,:o,'t',:action,'ref',1,0,200)"),{"a":actor,"o":org,"action":action})
        yield c
        c.rollback()
    engine.dispose()

def request(c,action=Action.ISSUE,version=0,active=False,rid="r",approver="admin-b"):
    snapshot=Grant("t","reviewer","b",active,"ref" if version else "",version,version>0)
    req=GrantRequest(rid,"t","a","reviewer","b","admin-a",action,version,snapshot.digest(),"ref",150)
    c.execute(text("INSERT INTO lab_review_grant_approvals VALUES (:id,:d,:a,0)"),{"id":rid,"d":req.digest(),"a":approver})
    return req

def test_issue_revoke_and_preserve(db):
    req=request(db)
    assert execute(db,req,now=100)["next_version"]==1
    db.exec_driver_sql("INSERT INTO commercial_outcome_reviews VALUES ('historical','ref')")
    db.exec_driver_sql("UPDATE users SET active=0 WHERE id='reviewer'")
    revoked=request(db,Action.REVOKE,1,True,"r2")
    assert execute(db,revoked,now=100)["next_version"]==2
    assert db.exec_driver_sql("SELECT active FROM commercial_task_review_grants").scalar_one()==0
    assert db.exec_driver_sql("SELECT count(*) FROM commercial_outcome_reviews").scalar_one()==1
    assert db.exec_driver_sql("SELECT count(*) FROM lab_review_grant_receipts").scalar_one()==2

@pytest.mark.parametrize("sql",[
    "UPDATE users SET active=0 WHERE id='reviewer'",
    "UPDATE users SET role='PRODUCER' WHERE id='reviewer'",
    "UPDATE users SET organization_id='a' WHERE id='reviewer'",
    "UPDATE users SET active=0 WHERE id='admin-b'",
    "UPDATE lab_review_grant_authorities SET active=0",
    "UPDATE lab_review_grant_authorities SET valid_until=99",
    "UPDATE journeys SET stakeholder_id='reviewer'",
    "UPDATE lab_review_grant_approvals SET digest='forged'",
    "UPDATE lab_review_grant_approvals SET approver_id='admin-a'",
])
def test_denials_leave_no_grant(db,sql):
    req=request(db)
    db.exec_driver_sql(sql)
    with pytest.raises(ValueError):execute(db,req,now=100)
    assert db.exec_driver_sql("SELECT count(*) FROM commercial_task_review_grants").scalar_one()==0
    assert db.exec_driver_sql("SELECT count(*) FROM lab_review_grant_receipts").scalar_one()==0
    assert db.exec_driver_sql("SELECT consumed FROM lab_review_grant_approvals").scalar_one()==0

def test_expired_replay_and_aba(db):
    initial=request(db)
    stale=request(db,rid="stale")
    with pytest.raises(ValueError):execute(db,initial,now=150)
    execute(db,initial,now=100)
    with pytest.raises(ValueError):execute(db,initial,now=100)
    execute(db,request(db,Action.REVOKE,1,True,"revoke"),now=100)
    with pytest.raises(ValueError):execute(db,stale,now=100)
    assert execute(db,request(db,Action.ISSUE,2,False,"reissue"),now=100)["next_version"]==3

def test_receipt_failure_rolls_back(db):
    req=request(db)
    db.exec_driver_sql("CREATE TRIGGER fail_receipt BEFORE INSERT ON lab_review_grant_receipts BEGIN SELECT RAISE(ABORT,'fixture failure'); END")
    from sqlalchemy.exc import IntegrityError
    with pytest.raises(IntegrityError):execute(db,req,now=100)
    assert db.exec_driver_sql("SELECT count(*) FROM commercial_task_review_grants").scalar_one()==0
    assert db.exec_driver_sql("SELECT count(*) FROM lab_review_grant_versions").scalar_one()==0
    assert db.exec_driver_sql("SELECT consumed FROM lab_review_grant_approvals").scalar_one()==0

def test_existing_unversioned_grant_denied(db):
    req=request(db)
    db.exec_driver_sql("INSERT INTO commercial_task_review_grants VALUES ('t','reviewer','b',1,'legacy')")
    with pytest.raises(ValueError):execute(db,req,now=100)
    assert db.exec_driver_sql("SELECT authority_ref FROM commercial_task_review_grants").scalar_one()=="legacy"
