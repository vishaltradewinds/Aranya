"""Immutable synthetic execution declaration linked to the exact assigned officer."""
from alembic import op
import sqlalchemy as sa

revision='0021_response_execution'
down_revision='0020_response_assignment'
branch_labels=None
depends_on=None
TABLE='wildfire_synthetic_executions'

def upgrade():
    dialect=op.get_bind().dialect.name
    if dialect not in ('sqlite','postgresql'):
        raise RuntimeError('Unsupported execution ledger dialect')
    op.create_index('uq_synthetic_response_actor','wildfire_synthetic_responses',
        ['observation_id','organization_id','unit_id','source_digest','assigned_to'],unique=True)
    op.create_table(TABLE,
        sa.Column('observation_id',sa.String(36),primary_key=True),
        sa.Column('organization_id',sa.String(40),nullable=False),
        sa.Column('unit_id',sa.String(40),nullable=False),
        sa.Column('source_digest',sa.String(64),nullable=False),
        sa.Column('executed_by',sa.String(40),nullable=False),
        sa.Column('outcome',sa.String(40),nullable=False),
        sa.Column('note',sa.String(1000),nullable=False),
        sa.Column('execution_digest',sa.String(64),nullable=False),
        sa.Column('recorded_at',sa.String(40),nullable=False),
        sa.Column('simulated',sa.Boolean(),nullable=False),
        sa.ForeignKeyConstraint(['observation_id','organization_id','unit_id','source_digest','executed_by'],
            ['wildfire_synthetic_responses.observation_id','wildfire_synthetic_responses.organization_id',
             'wildfire_synthetic_responses.unit_id','wildfire_synthetic_responses.source_digest',
             'wildfire_synthetic_responses.assigned_to']),
        sa.CheckConstraint("outcome IN ('EXERCISE_COMPLETED','EXERCISE_UNABLE_TO_COMPLETE')",name='ck_execution_outcome'),
        sa.CheckConstraint('simulated=true AND length(source_digest)=64 AND length(execution_digest)=64 AND length(note) BETWEEN 1 AND 1000',
                           name='ck_execution_boundary'))
    if dialect=='postgresql':
        op.execute("""CREATE FUNCTION public.aranya_guard_synthetic_executions()
            RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $$
            BEGIN RAISE EXCEPTION 'Protected synthetic execution' USING ERRCODE='23514'; END; $$""")
        op.execute('CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.wildfire_synthetic_executions FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_synthetic_executions()')
        op.execute('CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.wildfire_synthetic_executions FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_synthetic_executions()')
    else:
        for action in ('UPDATE','DELETE'):
            op.execute(f"""CREATE TRIGGER aranya_execution_{action.lower()} BEFORE {action} ON {TABLE}
                BEGIN SELECT RAISE(ABORT,'Protected synthetic execution'); END""")

def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
