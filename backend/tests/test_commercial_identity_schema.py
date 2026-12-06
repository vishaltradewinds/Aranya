"""Additive identity migration, independent ORM parity, and protected records."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateTable
from sqlalchemy.dialects import sqlite,postgresql
from alembic.migration import MigrationContext
from alembic.operations import Operations
from app.db import Base
import pytest

spec=spec_from_file_location('identity_migration',Path(__file__).resolve().parents[1]/'alembic'/'versions'/'0029_commercial_identity.py')
m=module_from_spec(spec);spec.loader.exec_module(m)

@pytest.fixture
def db():
    engine=sa.create_engine('sqlite:///:memory:')
    with engine.begin() as c:
        c.exec_driver_sql('PRAGMA foreign_keys=ON')
        c.exec_driver_sql('CREATE TABLE organizations (id VARCHAR(40) PRIMARY KEY)')
        c.exec_driver_sql('CREATE TABLE users (id VARCHAR(40) PRIMARY KEY, active BOOLEAN NOT NULL)')
        c.exec_driver_sql("INSERT INTO organizations VALUES ('o')")
        c.exec_driver_sql("INSERT INTO users VALUES ('a',1),('b',1),('target',0)")
        with Operations.context(MigrationContext.configure(c)):
            m.upgrade()
        yield c
    engine.dispose()

@pytest.mark.parametrize("dialect",[sqlite.dialect(),postgresql.dialect()])
def test_identity_orm_parity(dialect):
    frozen=m.identity_metadata()
    names={n for n in frozen.tables if n.startswith("commercial_identity_")}
    assert len(names)==7
    assert names=={n for n in Base.metadata.tables if n.startswith("commercial_identity_")}
    # Compare physical DDL; SQLAlchemy constraint rendering order may differ.
    for n in names:
        a,b=frozen.tables[n],Base.metadata.tables[n]
        def lines(t):
            return sorted(x.strip().rstrip(",") for x in str(CreateTable(t).compile(dialect=dialect)).splitlines() if x.strip())
        assert lines(a)==lines(b)

def test_additive_no_bootstrap(db):
    names=sa.inspect(db).get_table_names()
    assert len(names)==9
    assert [tuple(r) for r in db.exec_driver_sql('SELECT * FROM users ORDER BY id')]==[('a',1),('b',1),('target',0)]
    for name in names:
        if name.startswith('commercial_identity_'):
            assert db.exec_driver_sql(f'SELECT count(*) FROM {name}').scalar_one()==0

def insert_request(db):
    db.execute(sa.text("""INSERT INTO commercial_identity_requests (id,organization_id,initiator_id,target_id,action,target_role,expected_epoch,identity_binding,authority_ref,request_digest,created_at,expires_at)
        VALUES ('r','o','a','target','ACTIVATE',NULL,0,NULL,'fixture',:d,'2026-12-06','2026-12-07')"""),{'d':'a'*64})

@pytest.mark.parametrize('epoch',[-1,2147483648])
def test_invalid_epoch(db,epoch):
    with pytest.raises(IntegrityError):
        db.execute(sa.text("INSERT INTO commercial_identity_epochs VALUES ('target',:epoch)"),{'epoch':epoch})

def test_approval_digest_fk(db):
    insert_request(db)
    with pytest.raises(IntegrityError):
        db.execute(sa.text("INSERT INTO commercial_identity_approvals VALUES ('r','b',:d,'2026-12-06')"),{'d':'b'*64})

def test_request_immutable(db):
    insert_request(db)
    with pytest.raises(IntegrityError):
        db.exec_driver_sql("UPDATE commercial_identity_requests SET target_id='b' WHERE id='r'")
    with pytest.raises(IntegrityError):
        db.exec_driver_sql("DELETE FROM commercial_identity_requests WHERE id='r'")

def test_receipt_requires_approval(db):
    insert_request(db)
    with pytest.raises(IntegrityError):
        db.execute(sa.text("INSERT INTO commercial_identity_execution_receipts VALUES ('r','target',:d,:result,0,1,'2026-12-06')"),{'d':'a'*64,'result':'b'*64})

def test_duplicate_binding(db):
    insert_request(db)
    db.execute(sa.text("INSERT INTO commercial_identity_bindings VALUES ('target',:d,'r','2026-12-06')"),{'d':'a'*64})
    with pytest.raises(IntegrityError):
        db.execute(sa.text("INSERT INTO commercial_identity_bindings VALUES ('b',:d,'r','2026-12-06')"),{'d':'a'*64})

def test_downgrade_denied():
    with pytest.raises(RuntimeError):
        m.downgrade()
