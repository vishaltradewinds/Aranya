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



@pytest.fixture
def linkage_db():
    e=create_engine("sqlite://")
    with e.begin() as c:
        # Deliberately omit FKs to exercise detection of inconsistent imported
        # records; the actual migration has independent constraint tests.
        for ddl in (
            "CREATE TABLE commercial_outcome_reviews(outcome_id text PRIMARY KEY,task_id text,reviewer_id text,reviewer_org_id text,authority_ref text)",
            "CREATE TABLE commercial_review_grant_documentary_links(outcome_id text PRIMARY KEY,task_id text,reviewer_id text,authority_ref text,request_id text,grant_action text,grant_version int,grant_digest text)",
            "CREATE TABLE commercial_review_grant_requests(id text PRIMARY KEY,action text,authority_ref text,reviewer_org text)",
            "CREATE TABLE commercial_review_grant_receipts(request_id text PRIMARY KEY,task_id text,reviewer_id text,after_version int,after_digest text)",
            "CREATE TABLE commercial_review_grant_versions(task_id text,reviewer_id text,version int)",
            "CREATE TABLE commercial_task_review_grants(task_id text,reviewer_id text,active boolean)",
        ):c.exec_driver_sql(ddl)
        yield c
    e.dispose()


def test_empty_linkage_is_not_verified(linkage_db):
    from app.commercial_review_grant_readiness import assess_documentary_linkage
    report=assess_documentary_linkage(linkage_db)
    assert report["documentary_receipts"]==report["linked_receipts"]==0
    assert report["historical_authority_verified"] is False
    assert report["production_authorized"] is False


def seed_linkage(c):
    d="a"*64
    c.exec_driver_sql("INSERT INTO commercial_outcome_reviews VALUES ('o','t','r','b','ref'),('legacy','t','r','b','ref')")
    c.exec_driver_sql("INSERT INTO commercial_review_grant_documentary_links VALUES ('o','t','r','ref','q','ISSUE',5,?)",(d,))
    c.exec_driver_sql("INSERT INTO commercial_review_grant_requests VALUES ('q','ISSUE','ref','b')")
    c.exec_driver_sql("INSERT INTO commercial_review_grant_receipts VALUES ('q','t','r',5,?)",(d,))
    c.exec_driver_sql("INSERT INTO commercial_review_grant_versions VALUES ('t','r',6)")
    c.exec_driver_sql("INSERT INTO commercial_task_review_grants VALUES ('t','r',false)")


def test_historical_link_survives_revocation(linkage_db):
    from app.commercial_review_grant_readiness import assess_documentary_linkage
    seed_linkage(linkage_db)
    before=linkage_db.exec_driver_sql("SELECT * FROM commercial_review_grant_documentary_links").all()
    r=assess_documentary_linkage(linkage_db)
    assert r["documentary_receipts"]==2
    assert r["unlinked_receipts"]==r["linked_receipts"]==r["exact_structural_bindings"]==1
    assert r["linked_current_grant_inactive"]==r["linked_newer_current_version"]==1
    assert r["inconsistent_bindings"]==r["orphaned_links"]==0
    assert not r["historical_authority_verified"] and not r["legacy_backfill_authorized"]
    assert linkage_db.exec_driver_sql("SELECT * FROM commercial_review_grant_documentary_links").all()==before


@pytest.mark.parametrize("statement",[
    "UPDATE commercial_review_grant_documentary_links SET grant_digest='bad'",
    "UPDATE commercial_review_grant_documentary_links SET task_id='other'",
    "UPDATE commercial_review_grant_requests SET action='REVOKE'",
    "UPDATE commercial_review_grant_requests SET reviewer_org='other'",
    "DELETE FROM commercial_review_grant_receipts",
])
def test_inconsistent_bindings_not_counted_as_exact(linkage_db,statement):
    from app.commercial_review_grant_readiness import assess_documentary_linkage
    seed_linkage(linkage_db)
    linkage_db.exec_driver_sql(statement)
    r=assess_documentary_linkage(linkage_db)
    assert r["inconsistent_bindings"]==1 and r["exact_structural_bindings"]==0
    assert not r["historical_authority_verified"]


def test_missing_current_version_and_orphan(linkage_db):
    from app.commercial_review_grant_readiness import assess_documentary_linkage
    seed_linkage(linkage_db)
    linkage_db.exec_driver_sql("DELETE FROM commercial_review_grant_versions")
    linkage_db.exec_driver_sql("INSERT INTO commercial_review_grant_documentary_links SELECT 'orphan',task_id,reviewer_id,authority_ref,request_id,grant_action,grant_version,grant_digest FROM commercial_review_grant_documentary_links WHERE outcome_id='o'")
    r=assess_documentary_linkage(linkage_db)
    assert r["linked_missing_current_version"]==r["orphaned_links"]==1
    assert r["exact_structural_bindings"]==1
    assert not r["production_authorized"]



def test_missing_canonical_owner_is_ineligible(db):
    db.exec_driver_sql("UPDATE commercial_journey_scope SET owner_id='missing'")
    db.exec_driver_sql("UPDATE journeys SET stakeholder_id='missing'")
    db.exec_driver_sql("INSERT INTO commercial_task_review_grants VALUES ('t','reviewer','b',true,'ref')")
    report=assess_review_grants(db)
    reasons=report["review_grant_eligibility_reason_counts"]
    assert report["ineligible_active_review_grants"]==1
    assert reasons["owner_missing"]==1


def test_inactive_canonical_owner_is_ineligible(db):
    db.exec_driver_sql("UPDATE users SET active=false WHERE id='owner'")
    db.exec_driver_sql("INSERT INTO commercial_task_review_grants VALUES ('t','reviewer','b',true,'ref')")
    report=assess_review_grants(db)
    reasons=report["review_grant_eligibility_reason_counts"]
    assert report["ineligible_active_review_grants"]==1
    assert reasons["owner_inactive"]==1


def test_owner_membership_must_match_journey_scope_organization(db):
    db.exec_driver_sql("UPDATE users SET organization_id='b' WHERE id='owner'")
    db.exec_driver_sql("INSERT INTO commercial_task_review_grants VALUES ('t','reviewer','b',true,'ref')")
    report=assess_review_grants(db)
    reasons=report["review_grant_eligibility_reason_counts"]
    assert report["ineligible_active_review_grants"]==1
    assert reasons["owner_membership_mismatch"]==1


def test_cross_organization_reviewer_exception_is_preserved(db):
    db.exec_driver_sql("INSERT INTO commercial_task_review_grants VALUES ('t','reviewer','b',true,'ref')")
    report=assess_review_grants(db)
    assert report["active_grants_passing_structural_checks"]==1
    assert report["review_grant_eligibility_reason_counts"]["same_organization_review"]==0
