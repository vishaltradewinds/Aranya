"""Canonical consent metadata and additive SQLite migration."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
import pytest
import sqlalchemy as sa
from sqlalchemy.schema import CreateTable
from sqlalchemy.dialects import sqlite,postgresql
from sqlalchemy.exc import IntegrityError
from alembic.operations import Operations
from alembic.migration import MigrationContext
from app.db import Base

def revision(name):
    spec=spec_from_file_location(name,Path(__file__).resolve().parents[1]/"alembic"/"versions"/(name+".py"))
    mod=module_from_spec(spec);spec.loader.exec_module(mod);return mod

@pytest.mark.parametrize("dialect",[sqlite.dialect(),postgresql.dialect()])
def test_consent_ddl(dialect):
    m=sa.MetaData()
    for t in Base.metadata.sorted_tables:
        if t.name!="forest_identity_consents":t.to_metadata(m)
    frozen=revision("0033_forest_identity_consent").consent_metadata(m)
    assert str(CreateTable(frozen).compile(dialect=dialect))==str(CreateTable(Base.metadata.tables[frozen.name]).compile(dialect=dialect))

def test_sqlite_additive_empty_and_invalid_link():
    engine=sa.create_engine("sqlite://")
    with engine.begin() as c:
        c.exec_driver_sql("PRAGMA foreign_keys=ON")
        m=Base.metadata
        m.create_all(c,tables=[m.tables["organizations"],m.tables["users"]])
        with Operations.context(MigrationContext.configure(c)):
            revision("0032_forest_identity").upgrade()
            revision("0033_forest_identity_consent").upgrade()
        assert c.exec_driver_sql("SELECT count(*) FROM forest_identity_consents").scalar_one()==0
        assert set(c.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='forest_identity_consents'").scalars())=={"fi_validate_consent","aranya_forest_identity_consents_update","aranya_forest_identity_consents_delete"}
        with pytest.raises(IntegrityError):
            c.exec_driver_sql("INSERT INTO forest_identity_consents(request_id,stage) VALUES ('missing','REQUEST')")
    engine.dispose()

def test_no_destructive_downgrade():
    with pytest.raises(RuntimeError):revision("0033_forest_identity_consent").downgrade()
