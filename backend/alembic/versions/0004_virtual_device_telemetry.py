"""Simulation-only device keys and durable signed-event receipts."""
from alembic import op
import sqlalchemy as sa

revision = '0004_virtual_device_telemetry'
down_revision = '0003_wildfire_observation'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'virtual_device_keys',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('organization_id', sa.String(40), nullable=False),
        sa.Column('unit_id', sa.String(40), nullable=False),
        sa.Column('actor_id', sa.String(40), nullable=False),
        sa.Column('device', sa.String(30), nullable=False),
        sa.Column('public_key_hex', sa.String(64), nullable=False, unique=True),
        sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id', 'unit_id', 'actor_id'],
            ['forest_observation_grants.organization_id', 'forest_observation_grants.unit_id', 'forest_observation_grants.user_id']),
        sa.UniqueConstraint('organization_id', 'unit_id', 'actor_id', 'device'),
        sa.CheckConstraint("device IN ('camera-01','gas-01','weather-01')"),
    )
    op.create_table(
        'virtual_signed_events',
        sa.Column('key_id', sa.String(36), sa.ForeignKey('virtual_device_keys.id'), primary_key=True),
        sa.Column('run', sa.String(20), primary_key=True),
        sa.Column('sequence', sa.Integer(), primary_key=True),
        sa.Column('payload_hex', sa.Text(), nullable=False),
        sa.Column('signature_hex', sa.String(128), nullable=False),
        sa.Column('payload_sha256', sa.String(64), nullable=False),
        sa.Column('observation_id', sa.String(36), sa.ForeignKey('wildfire_observations.id'), unique=True),
        sa.CheckConstraint('sequence BETWEEN 1 AND 10000'),
    )


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
