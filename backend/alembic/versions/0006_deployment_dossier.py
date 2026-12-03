"""Synthetic deployment dossier intake, no permission or activation records."""
from alembic import op
import sqlalchemy as sa

revision = '0006_deployment_dossier'
down_revision = '0005_wildfire_review'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('forest_dossier_grants',
        sa.Column('organization_id', sa.String(40), primary_key=True),
        sa.Column('unit_id', sa.String(40), primary_key=True),
        sa.Column('user_id', sa.String(40), primary_key=True),
        sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id','user_id'],
            ['forest_context_grants.organization_id','forest_context_grants.unit_id','forest_context_grants.user_id']))
    op.create_table('forest_deployment_dossiers',
        sa.Column('organization_id', sa.String(40), primary_key=True),
        sa.Column('unit_id', sa.String(40), primary_key=True),
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('submitted_by', sa.String(40), nullable=False),
        sa.Column('request_key', sa.String(80), nullable=False),
        sa.Column('payload', sa.Text(), nullable=False),
        sa.Column('digest', sa.String(64), nullable=False),
        sa.Column('created_at', sa.String(40), nullable=False),
        sa.Column('review_requested_at', sa.String(40), nullable=True),
        sa.ForeignKeyConstraint(['organization_id','unit_id','submitted_by'],
            ['forest_context_grants.organization_id','forest_context_grants.unit_id','forest_context_grants.user_id']),
        sa.UniqueConstraint('organization_id','unit_id','submitted_by','request_key'),
        sa.CheckConstraint('length(digest)=64'))


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
