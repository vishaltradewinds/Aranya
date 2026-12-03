"""Synthetic IT provisioning and independent test authorisation."""
from alembic import op
import sqlalchemy as sa

revision = '0010_device_provisioning'
down_revision = '0009_set_device_binding'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('forest_device_admin_grants',
        sa.Column('organization_id', sa.String(40), primary_key=True),
        sa.Column('unit_id', sa.String(40), primary_key=True),
        sa.Column('set_id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.String(40), primary_key=True),
        sa.Column('action', sa.String(20), primary_key=True),
        sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id','set_id','user_id'], ['forest_asu_set_grants.organization_id','forest_asu_set_grants.unit_id','forest_asu_set_grants.set_id','forest_asu_set_grants.user_id']),
        sa.CheckConstraint("action IN ('REGISTER','APPROVE','REVOKE')"))
    op.create_table('virtual_device_provision_records',
        sa.Column('key_id', sa.String(36), sa.ForeignKey('virtual_device_keys.id'), primary_key=True),
        sa.Column('digest', sa.String(64), nullable=False),
        sa.Column('registered_by', sa.String(40), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('registered_at', sa.String(40), nullable=False),
        sa.Column('approved_by', sa.String(40), sa.ForeignKey('users.id')),
        sa.Column('approved_at', sa.String(40)),
        sa.Column('revoked_by', sa.String(40), sa.ForeignKey('users.id')),
        sa.Column('revoked_at', sa.String(40)),
        sa.CheckConstraint('approved_by IS NULL OR approved_by <> registered_by'),
        sa.CheckConstraint('(approved_by IS NULL) = (approved_at IS NULL)'),
        sa.CheckConstraint('(revoked_by IS NULL) = (revoked_at IS NULL)'))


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
