"""Forest identity migration, independent canonical DDL parity and constraints."""
import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateTable
from sqlalchemy.dialects import postgresql, sqlite
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
from alembic.migration import MigrationContext
from alembic.operations import Operations

spec=spec_from_file_location('forest_identity_migration',Path(__file__).resolve().parents[1]/'alembic'/'versions'/'0032_forest_identity.py')
migration=module_from_spec(spec);spec.loader.exec_module(migration)
from app.forest_identity_schema_candidate import candidate_metadata, PREFIX
from app.db import Base

@pytest.fixture
def db():
    engine=sa.create_engine("sqlite://")
    with engine.begin() as c:
        c.exec_driver_sql("PRAGMA foreign_keys=ON")
        m=candidate_metadata()
        m.create_all(c,tables=[m.tables['organizations'],m.tables['users']])
        with Operations.context(MigrationContext.configure(c)):
            migration.upgrade()
        c.execute(m.tables["organizations"].insert(),[dict(id="org"),dict(id="other")])
        c.execute(m.tables["users"].insert(),[dict(id=x) for x in ("a","b","target","other")])
        yield c,m
    engine.dispose()

def insert(db,name,**row):
    c,m=db
    c.execute(m.tables[PREFIX+name].insert(),row)

def authority(db,id="auth-a",actor="a",function="REQUEST",org="org"):
    insert(db,"authorities",id=id,actor_id=actor,organization_id=org,action="ENROLL",
           target_role="FOREST_FIELD",function=function,delegation_evidence_sha256="a"*64,
           valid_from=1,valid_until=1000,active=True)

def request(db,**changes):
    authority(db);authority(db,"auth-b","b","APPROVE")
    insert(db,"requests",**(dict(id="r",organization_id="org",target_id="target",initiator_id="a",
      initiator_authority_id="auth-a",action="ENROLL",target_role="FOREST_FIELD",
      expected_epoch=None,binding_sha256="b"*64,request_digest="c"*64,created_at=10,expires_at=100)|changes))

def approval(db,**changes):
    insert(db,"approvals",**(dict(request_id="r",organization_id="org",target_id="target",initiator_id="a",
        initiator_authority_id="auth-a",approver_id="b",authority_id="auth-b",action="ENROLL",
        target_role="FOREST_FIELD",request_digest="c"*64,approved_at=20)|changes))

def receipt(db,**changes):
    insert(db,"receipts",**(dict(request_id="r",target_id="target",action="ENROLL",request_digest="c"*64,
        result_digest="d"*64,before_epoch=None,after_epoch=0,executed_at=30)|changes))

@pytest.mark.parametrize("dialect",[sqlite.dialect(),postgresql.dialect()])
def test_frozen_schema_parity(dialect):
    m=migration.identity_metadata()
    names={n for n in m.tables if n.startswith(PREFIX)}
    assert len(names)==7 and names=={n for n in Base.metadata.tables if n.startswith(PREFIX) and n!="forest_identity_consents"}
    for n in names:
        def ddl(t):
            return sorted(x.strip().rstrip(",") for x in str(CreateTable(t).compile(dialect=dialect)).splitlines() if x.strip())
        assert ddl(m.tables[n])==ddl(Base.metadata.tables[n])

def test_empty_schema_no_bootstrap(db):
    c,m=db
    assert all(c.execute(sa.select(sa.func.count()).select_from(t)).scalar_one()==0
               for n,t in m.tables.items() if n.startswith(PREFIX))

def test_reference_links(db):
    request(db);approval(db)
    insert(db,"proofs",request_id="r",user_id="target",binding_sha256="b"*64,action="ENROLL",
           provider_evidence_sha256="e"*64,verified_at=5,valid_until=200,revoked=False)
    receipt(db)
    insert(db,"bindings",user_id="target",binding_sha256="b"*64,request_id="r",bound_at=30)
    insert(db,"epochs",user_id="target",epoch=0,last_request_id="r",binding_sha256="b"*64)
    assert db[0].exec_driver_sql("SELECT epoch FROM forest_identity_epochs").scalar_one()==0

@pytest.mark.parametrize("changes",[dict(target_id="a"),dict(organization_id="other"),
    dict(target_role="FOREST_IT"),dict(expected_epoch=0),dict(action="REVOKE",expected_epoch=0),
    dict(expires_at=1000)])
def test_request_rejects_scope_or_invalid_state(db,changes):
    with pytest.raises(IntegrityError):request(db,**changes)

@pytest.mark.parametrize("changes",[dict(approver_id="a"),dict(approver_id="target"),
    dict(authority_id="auth-a"),dict(request_digest="f"*64),dict(organization_id="other"),
    dict(initiator_id="other"),dict(target_role="FOREST_IT")])
def test_approval_rejects_substitution(db,changes):
    request(db)
    with pytest.raises(IntegrityError):approval(db,**changes)

def test_receipt_requires_approval(db):
    request(db)
    with pytest.raises(IntegrityError):receipt(db)

@pytest.mark.parametrize("changes",[dict(target_id="other"),dict(after_epoch=1),dict(request_digest="f"*64)])
def test_receipt_rejects_substitution(db,changes):
    request(db);approval(db)
    with pytest.raises(IntegrityError):receipt(db,**changes)

def test_binding_requires_receipt(db):
    request(db);approval(db)
    with pytest.raises(IntegrityError):
        insert(db,"bindings",user_id="target",binding_sha256="b"*64,request_id="r",bound_at=30)

def test_epoch_requires_exact_receipt_and_binding(db):
    request(db);approval(db);receipt(db)
    insert(db,"bindings",user_id="target",binding_sha256="b"*64,request_id="r",bound_at=30)
    for change in (dict(epoch=1),dict(binding_sha256="f"*64),dict(user_id="other")):
        with pytest.raises(IntegrityError):
            insert(db,"epochs",**(dict(user_id="target",epoch=0,last_request_id="r",binding_sha256="b"*64)|change))


@pytest.mark.parametrize("table,key", [("requests","id"),("approvals","request_id"),("receipts","request_id"),("bindings","user_id")])
def test_protected_rows(db,table,key):
    request(db);approval(db);receipt(db)
    insert(db,"bindings",user_id="target",binding_sha256="b"*64,request_id="r",bound_at=30)
    for stmt in (f"UPDATE {PREFIX+table} SET {key}={key}",f"DELETE FROM {PREFIX+table}"):
        with pytest.raises(IntegrityError):
            db[0].exec_driver_sql(stmt)

def test_downgrade_denied():
    with pytest.raises(RuntimeError):
        migration.downgrade()
