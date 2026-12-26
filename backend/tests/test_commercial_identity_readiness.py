"""Aggregate canonical readiness must not confuse fixture authority with release authority."""
import sqlalchemy as sa
import pytest
from app.commercial_identity_readiness import assess_canonical,CANONICAL_TABLES

@pytest.fixture
def db():
    e=sa.create_engine("sqlite://")
    with e.begin() as c:
        for ddl in (
            "CREATE TABLE users(id text,organization_id text,role text,active boolean)",
            "CREATE TABLE organizations(id text,org_type text)",
            "CREATE TABLE commercial_identity_epochs(user_id text,epoch int)",
            "CREATE TABLE commercial_identity_authorities(user_id text,organization_id text,scope text,authority_ref text,active boolean,valid_from text,valid_until text)",
            "CREATE TABLE commercial_identity_requests(id text,action text,target_id text,organization_id text,identity_binding text)",
            "CREATE TABLE commercial_identity_approvals(request_id text)",
            "CREATE TABLE commercial_identity_execution_receipts(request_id text,target_id text,before_epoch int,after_epoch int)",
            "CREATE TABLE commercial_identity_bindings(user_id text,binding text,request_id text)",
            "CREATE TABLE commercial_identity_enrollment_proofs(request_id text,binding text)",
        ):c.exec_driver_sql(ddl)
        c.exec_driver_sql("INSERT INTO organizations VALUES ('o','COMMERCIAL'),('f','FOREST_DEPARTMENT')")
        c.exec_driver_sql("INSERT INTO users VALUES ('a','o','ADMIN',true),('b','o','ADMIN',true),('t','o','FPO',true),('f','f','FOREST_FIELD',true)")
        yield c
    e.dispose()

def grant(c,user,scope,ref,valid=True):
    c.execute(sa.text("INSERT INTO commercial_identity_authorities VALUES (:u,'o',:s,:r,true,'2000-01-01',:end)"),
        {"u":user,"s":scope,"r":ref,"end":"2099-01-01" if valid else "2001-01-01"})

def test_no_implicit_authority(db):
    r=assess_canonical(db)
    assert r["active_commercial_missing_epoch"]==3
    assert r["canonical_record_counts"]==dict.fromkeys(CANONICAL_TABLES,0)
    assert r["organizations_with_current_authority_pair"]==0
    assert r["active_commercial_admin_records"]==2
    assert r["active_commercial_admins_with_epoch"]==0
    assert r["active_commercial_admins_with_current_authority_record"]==0
    assert r["readiness"]=="HOLD_NO_EXISTING_DUAL_CONTROL_PAIR"
    assert r["production_authorized"] is False

def test_exact_scope_reference_epoch(db):
    db.exec_driver_sql("INSERT INTO commercial_identity_epochs VALUES ('a',2),('b',2)")
    grant(db,"a","INVITE","same")
    grant(db,"b","INVITE","different")
    grant(db,"b","ACTIVATE","same")
    assert assess_canonical(db)["organizations_with_current_authority_pair"]==0
    grant(db,"b","INVITE","same")
    r=assess_canonical(db)
    assert r["current_authority_pair_groups_by_scope"]=={"INVITE":1,"ACTIVATE":0,"REVOKE":0}
    assert r["organizations_with_current_authority_pair"]==1
    assert r["active_commercial_missing_epoch"]==1
    assert r["production_authorized"] is False

def test_invalid_authorities(db):
    db.exec_driver_sql("INSERT INTO commercial_identity_epochs VALUES ('a',2),('t',1)")
    grant(db,"a","INVITE","ref",False)
    grant(db,"b","INVITE","ref")
    grant(db,"t","INVITE","ref")
    r=assess_canonical(db)
    assert r["ineligible_active_identity_authorities"]==3
    assert r["organizations_with_current_authority_pair"]==0

def test_binding_reconciliation(db):
    db.exec_driver_sql("INSERT INTO commercial_identity_bindings VALUES ('t','binding','r')")
    assert assess_canonical(db)["inconsistent_enrollment_bindings"]==1
    db.exec_driver_sql("INSERT INTO commercial_identity_requests VALUES ('r','INVITE','t','o','binding')")
    db.exec_driver_sql("INSERT INTO commercial_identity_execution_receipts VALUES ('r','t',NULL,0)")
    db.exec_driver_sql("INSERT INTO commercial_identity_enrollment_proofs VALUES ('r','binding')")
    assert assess_canonical(db)["inconsistent_enrollment_bindings"]==0
    db.exec_driver_sql("UPDATE commercial_identity_enrollment_proofs SET binding='other'")
    assert assess_canonical(db)["inconsistent_enrollment_bindings"]==1
