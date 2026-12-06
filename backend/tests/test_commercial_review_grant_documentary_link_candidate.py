"""Candidate-only relational integrity. No production migration."""
import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateTable
from sqlalchemy.dialects import postgresql
from app.commercial_review_grant_documentary_link_candidate import candidate_metadata,TABLE

@pytest.fixture
def db():
    m=candidate_metadata()
    e=sa.create_engine("sqlite:///:memory:")
    with e.begin() as c:
        c.exec_driver_sql("PRAGMA foreign_keys=ON")
        m.create_all(c)
        c.exec_driver_sql("INSERT INTO commercial_outcome_reviews VALUES ('o','t','r','ref'),('legacy','t','r','ref')")
        c.exec_driver_sql("INSERT INTO commercial_review_grant_requests VALUES ('issue','ISSUE','ref'),('revoke','REVOKE','ref'),('other','ISSUE','different')")
        c.execute(sa.text("INSERT INTO commercial_review_grant_receipts VALUES ('issue','t','r',5,:d),('revoke','t','r',6,:d),('other','t','r',7,:d)"),{"d":"a"*64})
        yield c,m
    e.dispose()

def insert(db,**changes):
    c,m=db
    row=dict(outcome_id="o",task_id="t",reviewer_id="r",authority_ref="ref",request_id="issue",grant_action="ISSUE",grant_version=5,grant_digest="a"*64)
    row.update(changes)
    c.execute(m.tables[TABLE].insert(),row)

def test_postgresql_ddl():
    ddl=str(CreateTable(candidate_metadata().tables[TABLE]).compile(dialect=postgresql.dialect()))
    for key in ("fk_crg_documentary_review","fk_crg_documentary_issue","fk_crg_documentary_receipt"):
        assert key in ddl

def test_exact_issue_link_and_legacy_preservation(db):
    insert(db)
    assert db[0].exec_driver_sql("SELECT grant_version FROM "+TABLE).scalar_one()==5
    assert db[0].exec_driver_sql("SELECT count(*) FROM commercial_outcome_reviews").scalar_one()==2
    assert db[0].exec_driver_sql("SELECT count(*) FROM "+TABLE).scalar_one()==1

@pytest.mark.parametrize("changes",[
    {"outcome_id":"unknown"},{"task_id":"foreign"},{"reviewer_id":"foreign"},
    {"authority_ref":"different"},{"request_id":"revoke","grant_version":6},
    {"request_id":"revoke","grant_action":"REVOKE","grant_version":6},
    {"request_id":"other","grant_version":7},{"grant_version":6},{"grant_digest":"b"*64},
])
def test_substitution_rejected(db,changes):
    with pytest.raises(IntegrityError):insert(db,**changes)
    assert db[0].exec_driver_sql("SELECT count(*) FROM "+TABLE).scalar_one()==0

def test_duplicate_link_denied(db):
    insert(db)
    with pytest.raises(IntegrityError):insert(db)
