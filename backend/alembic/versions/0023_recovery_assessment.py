"""Synthetic post-incident assessment. No field recovery or ecological claims."""
from alembic import op
import sqlalchemy as sa

revision='0023_recovery_assessment'
down_revision='0022_incident_closure'
branch_labels=None
depends_on=None
TABLE='wildfire_synthetic_recovery'

def upgrade():
    dialect=op.get_bind().dialect.name
    if dialect not in ('sqlite','postgresql'):
        raise RuntimeError('Unsupported recovery ledger dialect')
    op.create_table('forest_recovery_grants',
        sa.Column('organization_id',sa.String(40),primary_key=True),
        sa.Column('unit_id',sa.String(40),primary_key=True),
        sa.Column('user_id',sa.String(40),primary_key=True),
        sa.Column('active',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id','user_id'],
            ['forest_context_grants.organization_id','forest_context_grants.unit_id','forest_context_grants.user_id']))
    op.create_index('uq_closure_recovery_source','wildfire_synthetic_closures',
        ['observation_id','organization_id','unit_id','source_digest','execution_digest','closed_by'],unique=True)
    op.create_table(TABLE,
        sa.Column('observation_id',sa.String(36),primary_key=True),
        sa.Column('organization_id',sa.String(40),nullable=False),
        sa.Column('unit_id',sa.String(40),nullable=False),
        sa.Column('source_digest',sa.String(64),nullable=False),
        sa.Column('execution_digest',sa.String(64),nullable=False),
        sa.Column('closed_by',sa.String(40),nullable=False),
        sa.Column('assessed_by',sa.String(40),nullable=False),
        sa.Column('assessment_kind',sa.String(40),nullable=False),
        sa.Column('note',sa.String(1000),nullable=False),
        sa.Column('assessment_digest',sa.String(64),nullable=False),
        sa.Column('recorded_at',sa.String(40),nullable=False),
        sa.Column('simulated',sa.Boolean(),nullable=False),
        sa.ForeignKeyConstraint(['observation_id','organization_id','unit_id','source_digest','execution_digest','closed_by'],
            ['wildfire_synthetic_closures.observation_id','wildfire_synthetic_closures.organization_id',
             'wildfire_synthetic_closures.unit_id','wildfire_synthetic_closures.source_digest',
             'wildfire_synthetic_closures.execution_digest','wildfire_synthetic_closures.closed_by']),
        sa.ForeignKeyConstraint(['organization_id','unit_id','assessed_by'],
            ['forest_recovery_grants.organization_id','forest_recovery_grants.unit_id','forest_recovery_grants.user_id']),
        sa.CheckConstraint("assessment_kind IN ('BASELINE_REQUIRED','MONITORING_PLAN_REQUIRED','SPECIALIST_REVIEW_REQUIRED')",name='ck_recovery_assessment_kind'),
        sa.CheckConstraint('assessed_by<>closed_by AND simulated=true AND length(source_digest)=64 AND length(execution_digest)=64 AND length(assessment_digest)=64 AND length(note) BETWEEN 1 AND 1000',name='ck_recovery_boundary'))
    if dialect=='postgresql':
        op.execute("""CREATE FUNCTION public.aranya_guard_synthetic_recovery()
            RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $$
            BEGIN RAISE EXCEPTION 'Protected synthetic recovery assessment' USING ERRCODE='23514'; END; $$""")
        op.execute('CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.wildfire_synthetic_recovery FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_synthetic_recovery()')
        op.execute('CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.wildfire_synthetic_recovery FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_synthetic_recovery()')
    else:
        for action in ('UPDATE','DELETE'):
            op.execute(f"""CREATE TRIGGER aranya_recovery_{action.lower()} BEFORE {action} ON {TABLE}
                BEGIN SELECT RAISE(ABORT,'Protected synthetic recovery assessment'); END""")

def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
