"""Explicit gateway read grants, separate from submission and key lifecycle."""
from alembic import op
import sqlalchemy as sa
revision='0016_gateway_read_grants'
down_revision='0015_gateway_diagnostics'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('forest_gateway_read_grants',
        sa.Column('organization_id',sa.String(40),primary_key=True),
        sa.Column('unit_id',sa.String(40),primary_key=True),
        sa.Column('set_id',sa.String(36),primary_key=True),
        sa.Column('user_id',sa.String(40),primary_key=True),
        sa.Column('active',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id','set_id','user_id'],
            ['forest_asu_set_grants.organization_id','forest_asu_set_grants.unit_id','forest_asu_set_grants.set_id','forest_asu_set_grants.user_id']))

def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
