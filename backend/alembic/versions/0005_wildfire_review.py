"""Separate review authority and one terminal simulated decision per observation."""
from alembic import op
import sqlalchemy as sa

revision = '0005_wildfire_review'
down_revision = '0004_virtual_device_telemetry'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'forest_review_grants',
        sa.Column('organization_id', sa.String(40), primary_key=True),
        sa.Column('unit_id', sa.String(40), primary_key=True),
        sa.Column('user_id', sa.String(40), primary_key=True),
        sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id', 'unit_id', 'user_id'],
            ['forest_context_grants.organization_id', 'forest_context_grants.unit_id', 'forest_context_grants.user_id']),
    )
    op.create_table(
        'wildfire_review_decisions',
        sa.Column('observation_id', sa.String(36), sa.ForeignKey('wildfire_observations.id'), primary_key=True),
        sa.Column('reviewed_by', sa.String(40), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('decision', sa.String(40), nullable=False),
        sa.Column('reason', sa.String(1000), nullable=False),
        sa.Column('source_digest', sa.String(64), nullable=False),
        sa.Column('reviewed_at', sa.String(40), nullable=False),
        sa.CheckConstraint("decision IN ('SIMULATED_FIRE_SUPPORTED','DISMISSED')"),
        sa.CheckConstraint('length(reason) BETWEEN 1 AND 1000'),
    )


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
