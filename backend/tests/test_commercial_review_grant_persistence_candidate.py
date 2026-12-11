"""Schema contract only. No application schema creation or migration."""
import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateTable
from sqlalchemy.dialects import postgresql,sqlite
from app.commercial_review_grant_persistence_candidate import candidate_metadata,candidate_tables,PREFIX

@pytest.fixture
def db():
    m=candidate_metadata()
    e=sa.create_engine("sqlite:///:memory:")
    with e.begin() as c:
        c.exec_driver_sql("PRAGMA foreign_keys=ON")
        m.create_all(c)
        for uid in ("a","b","r"):
            c.exec_driver_sql("INSERT INTO users VALUES (?)",(uid,))
        for org in ("oa","ob"):
            c.exec_driver_sql("INSERT INTO organizations VALUES (?)",(org,))
        c.exec_driver_sql("INSERT INTO work_tasks VALUES ('t')")
        yield c,m
    e.dispose()

def insert(db,table,**values):
    c,m=db
    c.execute(m.tables[PREFIX+table].insert(),values)

from datetime import datetime,timezone,timedelta
NOW=datetime(2026,12,6,tzinfo=timezone.utc)

def req(db,**changes):
    values=dict(id="q",task_id="t",task_org="oa",reviewer_id="r",reviewer_org="ob",initiator_id="a",action="ISSUE",
                expected_version=0,expected_grant_digest="a"*64,authority_ref="ref",created_at=NOW,expires_at=NOW+timedelta(minutes=5),request_digest="b"*64)
    values.update(changes);insert(db,"requests",**values)

def approve(db,**changes):
    values=dict(request_id="q",request_digest="b"*64,reviewer_org="ob",initiator_id="a",reviewer_id="r",approver_id="b",approved_at=NOW)
    values.update(changes);insert(db,"approvals",**values)

def receipt(db,**changes):
    values=dict(request_id="q",request_digest="b"*64,task_id="t",reviewer_id="r",before_version=0,before_digest="a"*64,after_version=1,after_digest="c"*64,executed_at=NOW)
    values.update(changes);insert(db,"receipts",**values)

def version(db,**changes):
    values=dict(task_id="t",reviewer_id="r",version=1,grant_digest="c"*64,last_request_id="q")
    values.update(changes);insert(db,"versions",**values)

def test_candidate_is_additive():
    m=candidate_metadata()
    assert {t.name for t in candidate_tables(m)}=={PREFIX+n for n in ("authorities","requests","approvals","receipts","versions")}
    for t in candidate_tables(m):
        assert "CREATE TABLE" in str(CreateTable(t).compile(dialect=postgresql.dialect()))

def test_complete_receipt_binding(db):
    req(db);approve(db);receipt(db)
    db[0].exec_driver_sql("INSERT INTO commercial_task_review_grants VALUES ('t','r')")
    version(db)
    assert db[0].exec_driver_sql("SELECT version FROM commercial_review_grant_versions").scalar_one()==1

@pytest.mark.parametrize("change",[{"task_org":"ob"},{"initiator_id":"r"},{"action":"REVOKE"},{"expected_version":-1}])
def test_request_scope(db,change):
    with pytest.raises(IntegrityError):req(db,**change)

@pytest.mark.parametrize("change",[{"approver_id":"a"},{"approver_id":"r"},{"reviewer_org":"oa"},{"request_digest":"f"*64}])
def test_approval_binding(db,change):
    req(db)
    with pytest.raises(IntegrityError):approve(db,**change)

def test_no_receipt_without_approval(db):
    req(db)
    with pytest.raises(IntegrityError):receipt(db)

@pytest.mark.parametrize("change",[{"before_digest":"f"*64},{"after_version":2},{"reviewer_id":"b"}])
def test_receipt_exact_request(db,change):
    req(db);approve(db)
    with pytest.raises(IntegrityError):receipt(db,**change)

@pytest.mark.parametrize("change",[{"version":2},{"grant_digest":"f"*64},{"last_request_id":"missing"}])
def test_version_exact_receipt(db,change):
    req(db);approve(db);receipt(db)
    db[0].exec_driver_sql("INSERT INTO commercial_task_review_grants VALUES ('t','r')")
    with pytest.raises(IntegrityError):version(db,**change)

def test_no_version_without_canonical_grant(db):
    req(db);approve(db);receipt(db)
    with pytest.raises(IntegrityError):version(db)

def test_legacy_grant_remains_unversioned(db):
    db[0].exec_driver_sql("INSERT INTO commercial_task_review_grants VALUES ('t','r')")
    assert db[0].exec_driver_sql("SELECT count(*) FROM commercial_review_grant_versions").scalar_one()==0

@pytest.mark.parametrize("dialect",[sqlite.dialect(),postgresql.dialect()])
def test_frozen_migration_orm_and_candidate_parity(dialect):
    from importlib.util import spec_from_file_location,module_from_spec
    from pathlib import Path
    from app.db import Base
    spec=spec_from_file_location("grant_migration",Path(__file__).resolve().parents[1]/"alembic"/"versions"/"0030_commercial_review_grants.py")
    mod=module_from_spec(spec);spec.loader.exec_module(mod)
    def ddl(t):
        return sorted(x.strip().rstrip(",") for x in str(CreateTable(t).compile(dialect=dialect)).splitlines() if x.strip())
    for t in candidate_tables(candidate_metadata()):
        assert ddl(t)==ddl(mod.grant_metadata().tables[t.name])==ddl(Base.metadata.tables[t.name])
