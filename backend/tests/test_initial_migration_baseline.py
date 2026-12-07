"""Baseline equivalence at the freeze checkpoint, before future ORM changes."""
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite, postgresql
from sqlalchemy.schema import CreateTable, CreateIndex
from alembic.migration import MigrationContext
from alembic.operations import Operations
from app.db import Base


def revision():
    file = Path(__file__).resolve().parents[1] / 'alembic' / 'versions' / '0001_aranya_initial.py'
    spec = spec_from_file_location('frozen_aranya_initial', file)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ddl(metadata, dialect):
    return {
        table.name: (
            str(CreateTable(table).compile(dialect=dialect)),
            sorted(str(CreateIndex(i).compile(dialect=dialect)) for i in table.indexes),
        )
        for table in metadata.sorted_tables
    }


def test_frozen_baseline_ddl_equivalence():
    frozen = revision().baseline_metadata()
    assert len(frozen.tables) == 14
    assert frozen is not Base.metadata
    # This compares the physical DDL, not mutable ORM-side Python defaults.
    # If a later migration intentionally changes ORM schema, compare against
    # that revision's expected catalog rather than changing frozen 0001.
    for dialect in (sqlite.dialect(), postgresql.dialect()):
        current=ddl(Base.metadata,dialect)
        assert set(current)-set(frozen.tables)=={"commercial_lot_scope","commercial_lot_review_grants","commercial_journey_scope","commercial_handover_scope","commercial_task_evidence","commercial_task_review_grants","commercial_outcome_reviews","commercial_outcome_manifests","commercial_handover_packets","commercial_handover_acknowledgements","commercial_identity_epochs","commercial_identity_authorities","commercial_identity_requests","commercial_identity_approvals","commercial_identity_execution_receipts","commercial_identity_bindings","commercial_identity_enrollment_proofs","commercial_review_grant_authorities","commercial_review_grant_requests","commercial_review_grant_approvals","commercial_review_grant_receipts","commercial_review_grant_versions","commercial_review_grant_documentary_links","forest_identity_authorities","forest_identity_requests","forest_identity_approvals","forest_identity_receipts","forest_identity_bindings","forest_identity_proofs","forest_identity_epochs","forest_identity_consents"}
        assert ddl(frozen, dialect) == {name:current[name] for name in frozen.tables}


def test_initial_upgrade_is_repeatable_and_preserves_existing_data():
    rev = revision()
    engine = sa.create_engine('sqlite://')
    try:
        with engine.begin() as c:
            context = MigrationContext.configure(c)
            with Operations.context(context):
                rev.upgrade()
                c.execute(sa.text("INSERT INTO organizations (id,name,org_type,created_at) VALUES ('historical','Historical fixture','FOREST_DEPARTMENT','2026-01-01T00:00:00Z')"))
                rev.upgrade()
            assert sa.inspect(c).get_table_names() == sorted(rev.baseline_metadata().tables)
            assert c.execute(sa.text("SELECT name FROM organizations WHERE id='historical'")).scalar_one() == 'Historical fixture'
    finally:
        engine.dispose()
