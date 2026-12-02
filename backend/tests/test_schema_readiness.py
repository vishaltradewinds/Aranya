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
