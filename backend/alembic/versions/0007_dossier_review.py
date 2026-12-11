"""Independent synthetic dossier review; no operational approval."""
from alembic import op
import sqlalchemy as sa

revision='0007_dossier_review'
down_revision='0006_deployment_dossier'
branch_labels=None
depends_on=None


def upgrade():
    op.create_table('forest_dossier_review_grants',
        sa.Column('organization_id',sa.String(40),primary_key=True),
        sa.Column('unit_id',sa.String(40),primary_key=True),
        sa.Column('user_id',sa.String(40),primary_key=True),
        sa.Column('active',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id','user_id'],['forest_context_grants.organization_id','forest_context_grants.unit_id','forest_context_grants.user_id']))
    op.create_table('forest_dossier_reviews',
        sa.Column('organization_id',sa.String(40),primary_key=True),
        sa.Column('unit_id',sa.String(40),primary_key=True),
        sa.Column('dossier_id',sa.String(36),primary_key=True),
        sa.Column('reviewed_by',sa.String(40),nullable=False),
        sa.Column('digest',sa.String(64),nullable=False),
        sa.Column('decision',sa.String(40),nullable=False),
        sa.Column('reason',sa.String(1000),nullable=False),
        sa.Column('reviewed_at',sa.String(40),nullable=False),
        sa.ForeignKeyConstraint(['organization_id','unit_id','dossier_id'],['forest_deployment_dossiers.organization_id','forest_deployment_dossiers.unit_id','forest_deployment_dossiers.id']),
        sa.ForeignKeyConstraint(['organization_id','unit_id','reviewed_by'],['forest_dossier_review_grants.organization_id','forest_dossier_review_grants.unit_id','forest_dossier_review_grants.user_id']),
        sa.CheckConstraint("decision IN ('READY_FOR_SYNTHETIC_ASSESSMENT','RETURN_FOR_CORRECTION')"),
        sa.CheckConstraint('length(digest)=64'),sa.CheckConstraint('length(reason) BETWEEN 1 AND 1000'))


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
