import pytest
from sqlalchemy import create_engine, text
from app import schema_readiness as readiness


@pytest.fixture
def engine():
    db = create_engine("sqlite://")
    yield db
    db.dispose()


def test_development_connectivity(engine):
    readiness.check_database(engine, managed=False)


def test_managed_empty_migration_package(engine, monkeypatch):
    monkeypatch.setattr(readiness, "expected_heads", lambda: frozenset())
    with pytest.raises(RuntimeError, match="No migration"):
        readiness.check_database(engine, managed=True)


@pytest.mark.parametrize("current,ok", [(None, False), ("old", False), ("head", True), ("unknown", False)])
def test_revision_gate(engine, monkeypatch, current, ok):
    monkeypatch.setattr(readiness, "expected_heads", lambda: frozenset({"head"}))
    if current is not None:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)"))
            connection.execute(text("INSERT INTO alembic_version VALUES (:revision)"), {"revision": current})
    if ok:
        readiness.check_database(engine, managed=True)
    else:
        with pytest.raises(RuntimeError, match="revision mismatch"):
            readiness.check_database(engine, managed=True)


def test_connection_failure():
    db = create_engine("sqlite:////nonexistent_aranya_readiness_path/db.sqlite")
    with pytest.raises(Exception):
        readiness.check_database(db, managed=False)
    db.dispose()


def test_restricted_role_gate_rejects_non_postgres(engine):
    with engine.connect() as connection:
        with pytest.raises(RuntimeError, match='PostgreSQL role assurance'):
            readiness.check_runtime_role(connection)


@pytest.mark.parametrize('failed', [None, *readiness._ROLE_CHECKS, 'missing', 'null'])
def test_restricted_role_catalog_decision(failed):
    from types import SimpleNamespace
    row = {key: True for key in readiness._ROLE_CHECKS}
    if failed in readiness._ROLE_CHECKS:
        row[failed] = False
    elif failed == 'missing':
        row.pop('safe_flags')
    elif failed == 'null':
        row['safe_flags'] = None
    class Connection:
        dialect = SimpleNamespace(name='postgresql')
        def execute(self, statement):
            assert 'pg_catalog.pg_roles' in str(statement)
            return self
        def mappings(self):
            return self
        def one_or_none(self):
            return row
    if failed is None:
        readiness.check_runtime_role(Connection())
    else:
        with pytest.raises(RuntimeError, match='role is not permitted'):
            readiness.check_runtime_role(Connection())
