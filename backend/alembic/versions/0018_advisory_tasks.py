"""Append-only simulation task lifecycle. No operational permissions."""
from alembic import op
import sqlalchemy as sa

revision = '0018_advisory_tasks'
down_revision = '0017_advisory_runs'
branch_labels = None
depends_on = None
TABLE = 'forest_advisory_task_events'


def upgrade():
    dialect = op.get_bind().dialect.name
    if dialect not in ('sqlite','postgresql'):
        raise RuntimeError('Unsupported task ledger dialect')
    op.create_table(
        TABLE,
        sa.Column('organization_id', sa.String(40), primary_key=True),
        sa.Column('unit_id', sa.String(40), primary_key=True),
        sa.Column('set_id', sa.String(36), primary_key=True),
        sa.Column('actor_id', sa.String(40), primary_key=True),
        sa.Column('run', sa.String(20), primary_key=True),
        sa.Column('event_no', sa.Integer(), primary_key=True),
        sa.Column('state', sa.String(20), nullable=False),
        sa.Column('attempt', sa.Integer(), nullable=False),
        sa.Column('recorded_at', sa.String(40), nullable=False),
        sa.Column('lease_until', sa.String(40)),
        sa.Column('lease_sha256', sa.String(64)),
        sa.Column('algorithm', sa.String(64)),
        sa.Column('source_sha256', sa.String(64)),
        sa.Column('report_sha256', sa.String(64)),
        sa.ForeignKeyConstraint(['organization_id','unit_id','set_id','actor_id'],
            ['forest_asu_set_grants.organization_id','forest_asu_set_grants.unit_id',
             'forest_asu_set_grants.set_id','forest_asu_set_grants.user_id']),
        sa.ForeignKeyConstraint(['organization_id','unit_id','set_id','actor_id','run','algorithm','source_sha256'],
            ['forest_advisory_runs.organization_id','forest_advisory_runs.unit_id','forest_advisory_runs.set_id',
             'forest_advisory_runs.actor_id','forest_advisory_runs.run','forest_advisory_runs.algorithm',
             'forest_advisory_runs.source_sha256']),
        sa.CheckConstraint('event_no BETWEEN 1 AND 7 AND attempt BETWEEN 0 AND 3',name='ck_task_bounds'),
        sa.CheckConstraint("state IN ('QUEUED','RUNNING','RETRY_READY','ESCALATED','COMPLETED')",name='ck_task_state'),
        sa.CheckConstraint("(state='QUEUED' AND event_no=1 AND attempt=0) OR (state<>'QUEUED' AND event_no>1 AND attempt>0)",name='ck_task_initial'),
        sa.CheckConstraint("(state='RUNNING' AND lease_until IS NOT NULL AND lease_sha256 IS NOT NULL AND length(lease_sha256)=64) OR (state<>'RUNNING' AND lease_until IS NULL AND lease_sha256 IS NULL)",name='ck_task_lease'),
        sa.CheckConstraint("(state='COMPLETED' AND algorithm IS NOT NULL AND source_sha256 IS NOT NULL AND report_sha256 IS NOT NULL AND length(source_sha256)=64 AND length(report_sha256)=64) OR (state<>'COMPLETED' AND algorithm IS NULL AND source_sha256 IS NULL AND report_sha256 IS NULL)",name='ck_task_receipt'),
    )
    if dialect == 'postgresql':
        op.execute("""CREATE FUNCTION public.aranya_guard_forest_advisory_task_events()
            RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $$
            BEGIN RAISE EXCEPTION 'Protected advisory task event' USING ERRCODE='23514'; END; $$""")
        op.execute('CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.forest_advisory_task_events FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_forest_advisory_task_events()')
        op.execute('CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.forest_advisory_task_events FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_forest_advisory_task_events()')
    else:
        for action in ('UPDATE','DELETE'):
            op.execute(f"""CREATE TRIGGER aranya_task_{action.lower()} BEFORE {action} ON {TABLE}
                BEGIN SELECT RAISE(ABORT,'Protected advisory task event'); END""")


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
