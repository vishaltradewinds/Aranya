"""Frozen initial schema; do not import mutable application ORM models.

Reconciled against the identical table definitions on main and the development
branch as of 3 December 2026. Python-side ORM defaults are not DDL defaults.
Keep this revision ID and its historical physical schema stable. Existing
databases at this revision require catalog reconciliation, not re-execution.
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_aranya_initial"
down_revision = None
branch_labels = None
depends_on = None


def baseline_metadata():
    metadata = sa.MetaData()
    sa.Table("lots", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("producer_id", sa.String(100), nullable=False, index=True),
        sa.Column("product", sa.String(200), nullable=False),
        sa.Column("species", sa.String(200), nullable=True),
        sa.Column("quantity_kg", sa.Float, nullable=False),
        sa.Column("origin_state", sa.String(100), nullable=False, index=True),
        sa.Column("origin_district", sa.String(100), nullable=False, index=True),
        sa.Column("source_type", sa.String(100), nullable=False),
        sa.Column("evidence_status", sa.String(50), nullable=False),
        sa.Column("regulatory_status", sa.String(50), nullable=False),
        sa.Column("status", sa.String(50), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    sa.Table("audit_events", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("entity_id", sa.String(40), nullable=False, index=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("actor", sa.String(100), nullable=False),
        sa.Column("data", sa.JSON, nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    sa.Table("organizations", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("org_type", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    sa.Table("users", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.ForeignKey("organizations.id"), nullable=False, index=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("role", sa.String(50), nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    sa.Table("lot_transitions", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("lot_id", sa.ForeignKey("lots.id"), nullable=False, index=True),
        sa.Column("from_status", sa.String(50), nullable=False),
        sa.Column("to_status", sa.String(50), nullable=False),
        sa.Column("actor", sa.String(100), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    sa.Table("evidence", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("entity_id", sa.String(40), nullable=False, index=True),
        sa.Column("evidence_type", sa.String(50), nullable=False),
        sa.Column("status", sa.String(50), nullable=False),
        sa.Column("source", sa.String(200), nullable=False),
        sa.Column("reference", sa.String(500), nullable=False),
        sa.Column("metadata_json", sa.JSON, nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
    )
    sa.Table("networks", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("organization_id", sa.ForeignKey("organizations.id"), nullable=True, index=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("network_type", sa.String(80), nullable=False, index=True),
        sa.Column("description", sa.String(1000), nullable=True),
        sa.Column("capabilities", sa.JSON, nullable=False),
        sa.Column("needs", sa.JSON, nullable=False),
        sa.Column("jurisdiction", sa.String(200), nullable=True),
        sa.Column("active", sa.Boolean, nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    sa.Table("network_links", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("source_network_id", sa.ForeignKey("networks.id"), nullable=False, index=True),
        sa.Column("target_network_id", sa.ForeignKey("networks.id"), nullable=False, index=True),
        sa.Column("relation", sa.String(80), nullable=False),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("evidence_id", sa.String(40), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    sa.Table("journeys", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("stakeholder_id", sa.String(100), nullable=False, index=True),
        sa.Column("intent_type", sa.String(50), nullable=False, index=True),
        sa.Column("journey_key", sa.String(100), nullable=False, index=True),
        sa.Column("state", sa.String(50), nullable=False, index=True),
        sa.Column("intent_payload", sa.JSON, nullable=False),
        sa.Column("next_action", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    sa.Table("work_tasks", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("journey_id", sa.ForeignKey("journeys.id"), nullable=False, index=True),
        sa.Column("network_id", sa.ForeignKey("networks.id"), nullable=True, index=True),
        sa.Column("assigned_to", sa.String(100), nullable=True, index=True),
        sa.Column("task_type", sa.String(80), nullable=False, index=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("state", sa.String(50), nullable=False, index=True),
        sa.Column("quantity", sa.Float, nullable=True),
        sa.Column("unit", sa.String(30), nullable=True),
        sa.Column("location", sa.String(200), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("evidence_required", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    sa.Table("work_outcomes", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("task_id", sa.ForeignKey("work_tasks.id"), nullable=False, index=True),
        sa.Column("outcome_type", sa.String(80), nullable=False),
        sa.Column("state", sa.String(50), nullable=False, index=True),
        sa.Column("evidence_id", sa.String(40), nullable=True),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    sa.Table("handovers", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("task_id", sa.ForeignKey("work_tasks.id"), nullable=False, index=True),
        sa.Column("from_party", sa.String(100), nullable=False),
        sa.Column("to_party", sa.String(100), nullable=False),
        sa.Column("quantity", sa.Float, nullable=True),
        sa.Column("unit", sa.String(30), nullable=True),
        sa.Column("evidence_id", sa.String(40), nullable=True),
        sa.Column("state", sa.String(50), nullable=False, index=True),
        sa.Column("accepted_by", sa.String(100), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    sa.Table("settlements", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("task_id", sa.ForeignKey("work_tasks.id"), nullable=False, index=True),
        sa.Column("outcome_id", sa.ForeignKey("work_outcomes.id"), nullable=True, index=True),
        sa.Column("payer", sa.String(100), nullable=False),
        sa.Column("payee", sa.String(100), nullable=False),
        sa.Column("amount", sa.Float, nullable=False),
        sa.Column("currency", sa.String(10), nullable=False),
        sa.Column("basis", sa.String(500), nullable=False),
        sa.Column("state", sa.String(50), nullable=False, index=True),
        sa.Column("reference", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    sa.Table("evidence_objects", metadata,
        sa.Column("id", sa.String(40), primary_key=True, nullable=False),
        sa.Column("entity_id", sa.String(40), nullable=False, index=True),
        sa.Column("evidence_type", sa.String(50), nullable=False),
        sa.Column("object_uri", sa.String(1000), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False, index=True),
        sa.Column("mime_type", sa.String(100), nullable=True),
        sa.Column("size_bytes", sa.Integer, nullable=True),
        sa.Column("captured_by", sa.String(100), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("storage_status", sa.String(40), nullable=False),
    )
    return metadata


def upgrade():
    baseline_metadata().create_all(bind=op.get_bind())


def downgrade():
    raise RuntimeError("Destructive production rollback is disabled.")
