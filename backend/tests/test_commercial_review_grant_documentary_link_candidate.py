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


def test_populated_sqlite_parent_index_preflight():
    """Exercise frozen revisions 0026/0030 with populated parent records.

    SQLite supports additive UNIQUE indexes as foreign-key parent keys.
    Qualify this without rebuilding either immutable parent table or
    registering a new Alembic revision.
    """
    from importlib.util import spec_from_file_location, module_from_spec
    from pathlib import Path
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    def frozen(name):
        path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / (name + ".py")
        spec = spec_from_file_location(name, path)
        mod = module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    e = sa.create_engine("sqlite:///:memory:")
    try:
        with e.begin() as c:
            c.exec_driver_sql("PRAGMA foreign_keys=ON")
            for parent in ("organizations", "users", "work_tasks", "work_outcomes", "evidence_objects"):
                c.exec_driver_sql(f"CREATE TABLE {parent}(id VARCHAR(40) PRIMARY KEY)")
            for parent, ids in (("organizations", ("oa", "ob")), ("users", ("a", "b", "r")),
                                ("work_tasks", ("t",)), ("work_outcomes", ("o", "legacy")),
                                ("evidence_objects", ("e",))):
                for value in ids:
                    c.exec_driver_sql(f"INSERT INTO {parent} VALUES (?)", (value,))
            with Operations.context(MigrationContext.configure(c)):
                frozen("0026_commercial_task_evidence").upgrade()
                frozen("0030_commercial_review_grants").upgrade()
            h = "a" * 64
            c.exec_driver_sql("INSERT INTO commercial_task_evidence VALUES ('e','t','oa','a','DOCUMENT',?,?)", (h, b"x"))
            for outcome in ("o", "legacy"):
                c.exec_driver_sql("""INSERT INTO commercial_outcome_reviews VALUES
                    (?,'t','e','r','ob','ref',?,?,'historical review','2026-01-01')""", (outcome, h, h))
            c.exec_driver_sql("""INSERT INTO commercial_review_grant_requests
                (id,task_id,task_org,reviewer_id,reviewer_org,initiator_id,action,expected_version,
                 expected_grant_digest,authority_ref,created_at,expires_at,request_digest)
                VALUES ('q','t','oa','r','ob','a','ISSUE',0,?,'ref','2026-01-01','2026-01-02',?)""", (h, "b"*64))
            c.exec_driver_sql("""INSERT INTO commercial_review_grant_approvals
                VALUES ('q',?,'ob','a','r','b','2026-01-01')""", ("b"*64,))
            c.exec_driver_sql("""INSERT INTO commercial_review_grant_receipts
                VALUES ('q',?,'t','r',0,?,1,?,'2026-01-01')""", ("b"*64, h, "c"*64))
            parents = ("commercial_outcome_reviews", "commercial_review_grant_requests", "commercial_review_grant_receipts")
            def snapshot():
                return {p: (tuple(c.exec_driver_sql(f"SELECT * FROM {p} ORDER BY 1")),
                            tuple(c.exec_driver_sql("SELECT name,sql FROM sqlite_master WHERE tbl_name=? AND type IN ('table','trigger') ORDER BY name", (p,))))
                        for p in parents}
            before = snapshot()
            with Operations.context(MigrationContext.configure(c)):
                frozen("0031_commercial_grant_links").upgrade()
            assert snapshot() == before
            assert c.exec_driver_sql("SELECT count(*) FROM " + TABLE).scalar_one() == 0
            insert((c, candidate_metadata()), request_id="q", grant_version=1, grant_digest="c"*64)
            with pytest.raises(IntegrityError):
                insert((c, candidate_metadata()), outcome_id="legacy", task_id="foreign",
                       request_id="q", grant_version=1, grant_digest="c"*64)
            with pytest.raises(IntegrityError):
                c.exec_driver_sql("UPDATE commercial_outcome_reviews SET note='changed' WHERE outcome_id='legacy'")
            with pytest.raises(IntegrityError):
                c.exec_driver_sql("DELETE FROM commercial_review_grant_requests WHERE id='q'")
            assert snapshot() == before
            assert c.exec_driver_sql("PRAGMA foreign_key_check").all() == []
            assert c.exec_driver_sql("SELECT outcome_id FROM " + TABLE).scalars().all() == ["o"]
            for statement in ("UPDATE "+TABLE+" SET grant_version=2", "DELETE FROM "+TABLE):
                with pytest.raises(IntegrityError):
                    c.exec_driver_sql(statement)
            with pytest.raises(RuntimeError):
                frozen("0031_commercial_grant_links").downgrade()
    finally:
        e.dispose()


def test_documentary_link_orm_parity():
    from app.db import Base
    from sqlalchemy.dialects import sqlite
    for dialect in (sqlite.dialect(), postgresql.dialect()):
        def ddl(t):
            return sorted(x.strip().rstrip(",") for x in str(CreateTable(t).compile(dialect=dialect)).splitlines() if x.strip())
        assert ddl(candidate_metadata().tables[TABLE]) == ddl(Base.metadata.tables[TABLE])
