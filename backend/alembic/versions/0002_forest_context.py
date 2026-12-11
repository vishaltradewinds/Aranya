"""Add explicit departmental units and direct read grants; no implicit authority."""
from alembic import op
import sqlalchemy as sa

revision = "0002_forest_context"
down_revision = "0001_aranya_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "forest_units",
        sa.Column("organization_id", sa.String(40), sa.ForeignKey("organizations.id"), primary_key=True),
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("parent_id", sa.String(40)),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(50), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["organization_id", "parent_id"], ["forest_units.organization_id", "forest_units.id"], name="fk_forest_unit_parent"),
        sa.CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_forest_unit_not_self"),
    )
    op.create_table(
        "forest_context_grants",
        sa.Column("organization_id", sa.String(40), primary_key=True),
        sa.Column("unit_id", sa.String(40), primary_key=True),
        sa.Column("user_id", sa.String(40), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["organization_id", "unit_id"], ["forest_units.organization_id", "forest_units.id"], name="fk_forest_grant_unit"),
    )


def downgrade():
    raise RuntimeError("Destructive rollback is disabled; use approved recovery.")
