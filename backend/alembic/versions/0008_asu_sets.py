"""Synthetic ASU set registry and explicit per-set grants."""
from alembic import op
import sqlalchemy as sa

revision = '0008_asu_sets'
down_revision = '0007_dossier_review'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('forest_asu_sets',
        sa.Column('organization_id', sa.String(40), primary_key=True),
        sa.Column('unit_id', sa.String(40), primary_key=True),
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('label', sa.String(100), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id'], ['forest_units.organization_id','forest_units.id']),
        sa.CheckConstraint('length(id) BETWEEN 1 AND 36'))
    op.create_table('forest_asu_set_grants',
        sa.Column('organization_id', sa.String(40), primary_key=True),
        sa.Column('unit_id', sa.String(40), primary_key=True),
        sa.Column('set_id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.String(40), primary_key=True),
        sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id','set_id'], ['forest_asu_sets.organization_id','forest_asu_sets.unit_id','forest_asu_sets.id']),
        sa.ForeignKeyConstraint(['organization_id','unit_id','user_id'], ['forest_context_grants.organization_id','forest_context_grants.unit_id','forest_context_grants.user_id']))


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
