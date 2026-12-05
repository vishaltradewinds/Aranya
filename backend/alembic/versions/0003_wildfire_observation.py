"""Simulation-only wildfire observations and explicit submission authority."""
from alembic import op
import sqlalchemy as sa

revision = "0003_wildfire_observation"
down_revision = "0002_forest_context"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "forest_observation_grants",
        sa.Column("organization_id", sa.String(40), primary_key=True),
        sa.Column("unit_id", sa.String(40), primary_key=True),
        sa.Column("user_id", sa.String(40), primary_key=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["organization_id", "unit_id", "user_id"],
                                ["forest_context_grants.organization_id", "forest_context_grants.unit_id", "forest_context_grants.user_id"],
                                name="fk_observation_context_grant"),
    )
    op.create_table(
        "wildfire_observations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(40), nullable=False),
        sa.Column("unit_id", sa.String(40), nullable=False),
        sa.Column("submitted_by", sa.String(40), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("client_event_id", sa.String(80), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("observed_at", sa.String(40), nullable=False),
        sa.Column("received_at", sa.String(40), nullable=False),
        sa.Column("note", sa.String(1000), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("simulated", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id", "unit_id"], ["forest_units.organization_id", "forest_units.id"], name="fk_observation_unit"),
        sa.UniqueConstraint("organization_id", "unit_id", "submitted_by", "client_event_id", name="uq_observation_replay"),
        sa.CheckConstraint("simulated = true", name="ck_observation_simulation_only"),
        sa.CheckConstraint("kind IN ('SMOKE','FLAME','HEAT','OTHER')", name="ck_observation_kind"),
    )


def downgrade():
    raise RuntimeError("Destructive rollback is disabled; use approved recovery.")
