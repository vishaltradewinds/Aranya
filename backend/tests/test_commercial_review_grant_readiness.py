"""Read-only grant classification, overlap and historical preservation."""
import pytest
from sqlalchemy import create_engine
from app.commercial_review_grant_readiness import assess_review_grants

@pytest.fixture
def db():
    engine=create_engine("sqlite://")
    with engine.begin() as c:
        for ddl in (
            "CREATE TABLE users(id text,organization_id text,role text,active boolean)",
            "CREATE TABLE organizations(id text,org_type text)",
            "CREATE TABLE work_tasks(id text,journey_id text)",
            "CREATE TABLE journeys(id text,stakeholder_id text)",
            "CREATE TABLE commercial_journey_scope(journey_id text,owner_id text,organization_id text)",
            "CREATE TABLE commercial_task_review_grants(task_id text,reviewer_id text,reviewer_org_id text,active boolean,authority_ref text)",
            "CREATE TABLE commercial_outcome_reviews(task_id text,reviewer_id text,reviewer_org_id text,authority_ref text)",
        ):c.exec_driver_sql(ddl)
        c.exec_driver_sql("INSERT INTO organizations VALUES ('a','COMMERCIAL'),('b','COMMERCIAL'),('f','FOREST_DEPARTMENT')")
        c.exec_driver_sql("INSERT INTO users VALUES ('owner','a','PRODUCER',true),('reviewer','b','COMPLIANCE',true),('same','a','COMPLIANCE',true),('inactive','b','COMPLIANCE',false),('forest','f','COMPLIANCE',true)")
        c.exec_driver_sql("INSERT INTO journeys VALUES ('j','owner')")
        c.exec_driver_sql("INSERT INTO commercial_journey_scope VALUES ('j','owner','a')")
        c.exec_driver_sql("INSERT INTO work_tasks VALUES ('t','j')")
        yield c
    engine.dispose()

def test_valid_structural_not_verified_authority(db):
    db.exec_driver_sql("INSERT INTO commercial_task_review_grants VALUES ('t','reviewer','b',true,'ref')")
    report=assess_review_grants(db)
    assert report["active_grants_passing_structural_checks"]==1
    assert report["ineligible_active_review_grants"]==0
    assert not report["grant_authority_verified"] and not report["grant_mutation_authorized"]

def test_overlap_count_distinct_grants(db):
    db.exec_driver_sql("INSERT INTO commercial_task_review_grants VALUES ('t','owner','a',true,' '),('t','same','a',true,'ref'),('t','inactive','b',true,'ref'),('t','forest','f',true,'ref'),('t','reviewer','b',false,'ref')")
    report=assess_review_grants(db)
    assert report["review_grants"]==5 and report["active_review_grants"]==4
    assert report["ineligible_active_review_grants"]==4
    reasons=report["review_grant_eligibility_reason_counts"]
    assert reasons["self_review"]==1 and reasons["same_organization_review"]==2
    assert reasons["reviewer_role_invalid"]==1 and reasons["authority_reference_missing"]==1
    assert reasons["reviewer_inactive"]==1 and reasons["reviewer_organization_invalid"]==1
    assert sum(reasons.values())>4

def test_missing_scope_and_membership(db):
    db.exec_driver_sql("INSERT INTO commercial_task_review_grants VALUES ('absent','reviewer','a',true,'ref')")
    report=assess_review_grants(db)
    assert report["ineligible_active_review_grants"]==1
    assert report["review_grant_eligibility_reason_counts"]["task_scope_missing"]==1
    assert report["review_grant_eligibility_reason_counts"]["reviewer_membership_mismatch"]==1

def test_historical_receipt_not_retroactively_invalidated(db):
    db.exec_driver_sql("INSERT INTO commercial_task_review_grants VALUES ('t','reviewer','b',false,'new')")
    db.exec_driver_sql("INSERT INTO commercial_outcome_reviews VALUES ('t','reviewer','b','old'),('t','same','a','ref')")
    before=db.exec_driver_sql("SELECT * FROM commercial_outcome_reviews ORDER BY reviewer_id").all()
    r=assess_review_grants(db)
    assert r["historical_review_receipts"]=={"total":2,"missing_grant":1,"inactive_grant":1,"changed_reference":1}
    assert r["historical_receipt_validity_determined"] is False
    assert db.exec_driver_sql("SELECT * FROM commercial_outcome_reviews ORDER BY reviewer_id").all()==before
