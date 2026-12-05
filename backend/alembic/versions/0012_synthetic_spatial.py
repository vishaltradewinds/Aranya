"""Synthetic local-grid jurisdiction envelopes and set points; no real GIS data."""
from alembic import op
import sqlalchemy as sa

revision = '0012_synthetic_spatial'
down_revision = '0011_device_reception'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('forest_spatial_grants',
        sa.Column('organization_id', sa.String(40), primary_key=True),
        sa.Column('unit_id', sa.String(40), primary_key=True),
        sa.Column('user_id', sa.String(40), primary_key=True),
        sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id','user_id'], ['forest_context_grants.organization_id','forest_context_grants.unit_id','forest_context_grants.user_id']))
    op.create_table('forest_synthetic_envelopes',
        sa.Column('organization_id', sa.String(40), primary_key=True),
        sa.Column('unit_id', sa.String(40), primary_key=True),
        *[sa.Column(n,sa.Integer(),nullable=False) for n in ('min_x','min_y','max_x','max_y')],
        sa.Column('active',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id'],['forest_units.organization_id','forest_units.id']),
        sa.CheckConstraint('0 <= min_x AND min_x < max_x AND max_x <= 1000000 AND 0 <= min_y AND min_y < max_y AND max_y <= 1000000'))
    op.create_table('forest_synthetic_set_points',
        sa.Column('organization_id',sa.String(40),primary_key=True),
        sa.Column('unit_id',sa.String(40),primary_key=True),
        sa.Column('set_id',sa.String(36),primary_key=True),
        sa.Column('x',sa.Integer(),nullable=False),
        sa.Column('y',sa.Integer(),nullable=False),
        sa.Column('active',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id'],['forest_synthetic_envelopes.organization_id','forest_synthetic_envelopes.unit_id']),
        sa.ForeignKeyConstraint(['organization_id','unit_id','set_id'],['forest_asu_sets.organization_id','forest_asu_sets.unit_id','forest_asu_sets.id']),
        sa.CheckConstraint('x BETWEEN 0 AND 1000000 AND y BETWEEN 0 AND 1000000'))


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
