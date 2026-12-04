"""Separate authority for immutable closure of a completed synthetic exercise."""
from alembic import op
import sqlalchemy as sa

revision='0022_incident_closure'
down_revision='0021_response_execution'
branch_labels=None
depends_on=None
TABLE='wildfire_synthetic_closures'

def upgrade():
    dialect=op.get_bind().dialect.name
    if dialect not in ('sqlite','postgresql'):
        raise RuntimeError('Unsupported closure ledger dialect')
    op.create_table('forest_closure_grants',
        sa.Column('organization_id',sa.String(40),primary_key=True),
        sa.Column('unit_id',sa.String(40),primary_key=True),
        sa.Column('user_id',sa.String(40),primary_key=True),
        sa.Column('active',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id','user_id'],
          ['forest_context_grants.organization_id','forest_context_grants.unit_id','forest_context_grants.user_id']))
    op.create_index('uq_execution_closure_source','wildfire_synthetic_executions',
        ['observation_id','organization_id','unit_id','source_digest','executed_by','execution_digest','outcome'],unique=True)
    op.create_index('uq_response_closure_actor','wildfire_synthetic_responses',
        ['observation_id','organization_id','unit_id','source_digest','assigned_by'],unique=True)
    op.create_index('uq_incident_closure_actor','wildfire_synthetic_incidents',
        ['observation_id','organization_id','unit_id','source_digest','opened_by'],unique=True)
    op.create_table(TABLE,
        sa.Column('observation_id',sa.String(36),primary_key=True),
        sa.Column('organization_id',sa.String(40),nullable=False),
        sa.Column('unit_id',sa.String(40),nullable=False),
        sa.Column('source_digest',sa.String(64),nullable=False),
        sa.Column('execution_digest',sa.String(64),nullable=False),
        sa.Column('executed_by',sa.String(40),nullable=False),
        sa.Column('outcome',sa.String(40),nullable=False),
        sa.Column('assigned_by',sa.String(40),nullable=False),
        sa.Column('opened_by',sa.String(40),nullable=False),
        sa.Column('closed_by',sa.String(40),nullable=False),
        sa.Column('reason',sa.String(1000),nullable=False),
        sa.Column('closed_at',sa.String(40),nullable=False),
        sa.Column('simulated',sa.Boolean(),nullable=False),
        sa.ForeignKeyConstraint(['observation_id','organization_id','unit_id','source_digest','executed_by','execution_digest','outcome'],
            ['wildfire_synthetic_executions.observation_id','wildfire_synthetic_executions.organization_id',
             'wildfire_synthetic_executions.unit_id','wildfire_synthetic_executions.source_digest',
             'wildfire_synthetic_executions.executed_by','wildfire_synthetic_executions.execution_digest','wildfire_synthetic_executions.outcome']),
        sa.ForeignKeyConstraint(['observation_id','organization_id','unit_id','source_digest','assigned_by'],
            ['wildfire_synthetic_responses.observation_id','wildfire_synthetic_responses.organization_id',
             'wildfire_synthetic_responses.unit_id','wildfire_synthetic_responses.source_digest','wildfire_synthetic_responses.assigned_by']),
        sa.ForeignKeyConstraint(['observation_id','organization_id','unit_id','source_digest','opened_by'],
            ['wildfire_synthetic_incidents.observation_id','wildfire_synthetic_incidents.organization_id',
             'wildfire_synthetic_incidents.unit_id','wildfire_synthetic_incidents.source_digest','wildfire_synthetic_incidents.opened_by']),
        sa.ForeignKeyConstraint(['organization_id','unit_id','closed_by'],
            ['forest_closure_grants.organization_id','forest_closure_grants.unit_id','forest_closure_grants.user_id']),
        sa.CheckConstraint("outcome='EXERCISE_COMPLETED' AND simulated=true",name='ck_closure_completed_simulation'),
        sa.CheckConstraint('closed_by<>executed_by AND closed_by<>assigned_by AND closed_by<>opened_by',
                           name='ck_closure_independence'),
        sa.CheckConstraint('length(source_digest)=64 AND length(execution_digest)=64 AND length(reason) BETWEEN 1 AND 1000',
                           name='ck_closure_evidence'))
    if dialect=='postgresql':
        op.execute("""CREATE FUNCTION public.aranya_guard_synthetic_closures()
            RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $$
            BEGIN RAISE EXCEPTION 'Protected synthetic closure' USING ERRCODE='23514'; END; $$""")
        op.execute('CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.wildfire_synthetic_closures FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_synthetic_closures()')
        op.execute('CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.wildfire_synthetic_closures FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_synthetic_closures()')
    else:
        for action in ('UPDATE','DELETE'):
            op.execute(f"""CREATE TRIGGER aranya_closure_{action.lower()} BEFORE {action} ON {TABLE}
                BEGIN SELECT RAISE(ABORT,'Protected synthetic closure'); END""")

def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
