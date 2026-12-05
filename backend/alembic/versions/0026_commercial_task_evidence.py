"""Transactional task evidence and independently scoped documentary review."""
from alembic import op
import sqlalchemy as sa

revision='0026_commercial_task_evidence'
down_revision='0025_commercial_work_scope'
branch_labels=None
depends_on=None

def upgrade():
    dialect=op.get_bind().dialect.name
    if dialect not in ('postgresql','sqlite'):
        raise RuntimeError('Unsupported task evidence dialect')
    op.create_table('commercial_task_evidence',
        sa.Column('evidence_id',sa.String(40),sa.ForeignKey('evidence_objects.id'),primary_key=True),
        sa.Column('task_id',sa.String(40),sa.ForeignKey('work_tasks.id'),nullable=False),
        sa.Column('organization_id',sa.String(40),sa.ForeignKey('organizations.id'),nullable=False),
        sa.Column('owner_id',sa.String(40),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('evidence_type',sa.String(50),nullable=False),
        sa.Column('content_hash',sa.String(64),nullable=False),
        sa.Column('payload',sa.LargeBinary(),nullable=False),
        sa.CheckConstraint('length(content_hash)=64 AND length(payload) BETWEEN 1 AND 1048576',name='ck_task_evidence_payload'))
    op.create_table('commercial_task_review_grants',
        sa.Column('task_id',sa.String(40),sa.ForeignKey('work_tasks.id'),primary_key=True),
        sa.Column('reviewer_id',sa.String(40),sa.ForeignKey('users.id'),primary_key=True),
        sa.Column('reviewer_org_id',sa.String(40),sa.ForeignKey('organizations.id'),nullable=False),
        sa.Column('active',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.Column('authority_ref',sa.String(500),nullable=False),
        sa.CheckConstraint('length(authority_ref) BETWEEN 1 AND 500',name='ck_task_review_authority'))
    op.create_table('commercial_outcome_reviews',
        sa.Column('outcome_id',sa.String(40),sa.ForeignKey('work_outcomes.id'),primary_key=True),
        sa.Column('task_id',sa.String(40),sa.ForeignKey('work_tasks.id'),nullable=False),
        sa.Column('evidence_id',sa.String(40),sa.ForeignKey('commercial_task_evidence.evidence_id'),nullable=False),
        sa.Column('reviewer_id',sa.String(40),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('reviewer_org_id',sa.String(40),sa.ForeignKey('organizations.id'),nullable=False),
        sa.Column('authority_ref',sa.String(500),nullable=False),
        sa.Column('content_hash',sa.String(64),nullable=False),
        sa.Column('outcome_digest',sa.String(64),nullable=False),
        sa.Column('note',sa.String(1000),nullable=False),
        sa.Column('recorded_at',sa.DateTime(timezone=True),nullable=False),
        sa.CheckConstraint('length(content_hash)=64 AND length(outcome_digest)=64 AND length(note) BETWEEN 1 AND 1000',name='ck_outcome_review_digest'))
    for table in ('commercial_task_evidence','commercial_outcome_reviews'):
        if dialect=='postgresql':
            op.execute(f"""CREATE FUNCTION public.aranya_guard_{table}()
                RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $$
                BEGIN RAISE EXCEPTION 'Protected commercial evidence record' USING ERRCODE='23514'; END; $$""")
            op.execute(f'CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.{table} FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_{table}()')
            op.execute(f'CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.{table} FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_{table}()')
        else:
            for action in ('UPDATE','DELETE'):
                op.execute(f"""CREATE TRIGGER aranya_{table}_{action.lower()} BEFORE {action} ON {table}
                    BEGIN SELECT RAISE(ABORT,'Protected commercial evidence record'); END""")

def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
