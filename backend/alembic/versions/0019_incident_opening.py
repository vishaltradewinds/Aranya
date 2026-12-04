"""Explicit synthetic incident opening authority and immutable source binding."""
from alembic import op
import sqlalchemy as sa

revision = '0019_incident_opening'
down_revision = '0018_advisory_tasks'
branch_labels = None
depends_on = None
TABLE = 'wildfire_synthetic_incidents'


def upgrade():
    dialect = op.get_bind().dialect.name
    if dialect not in ('sqlite','postgresql'):
        raise RuntimeError('Unsupported incident ledger dialect')
    op.create_table(
        'forest_incident_grants',
        sa.Column('organization_id', sa.String(40), primary_key=True),
        sa.Column('unit_id', sa.String(40), primary_key=True),
        sa.Column('user_id', sa.String(40), primary_key=True),
        sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id','user_id'],
            ['forest_context_grants.organization_id','forest_context_grants.unit_id','forest_context_grants.user_id']),
    )
    op.create_index('uq_incident_observation_source','wildfire_observations',
        ['id','organization_id','unit_id','payload_sha256','submitted_by'],unique=True)
    op.create_index('uq_incident_review_source','wildfire_review_decisions',
        ['observation_id','source_digest','reviewed_by','decision'],unique=True)
    op.create_table(
        TABLE,
        sa.Column('observation_id',sa.String(36),primary_key=True),
        sa.Column('organization_id',sa.String(40),nullable=False),
        sa.Column('unit_id',sa.String(40),nullable=False),
        sa.Column('source_digest',sa.String(64),nullable=False),
        sa.Column('submitted_by',sa.String(40),nullable=False),
        sa.Column('reviewed_by',sa.String(40),nullable=False),
        sa.Column('review_decision',sa.String(40),nullable=False),
        sa.Column('opened_by',sa.String(40),nullable=False),
        sa.Column('opened_at',sa.String(40),nullable=False),
        sa.Column('reason',sa.String(1000),nullable=False),
        sa.Column('simulated',sa.Boolean(),nullable=False),
        sa.ForeignKeyConstraint(['observation_id','organization_id','unit_id','source_digest','submitted_by'],
            ['wildfire_observations.id','wildfire_observations.organization_id','wildfire_observations.unit_id',
             'wildfire_observations.payload_sha256','wildfire_observations.submitted_by']),
        sa.ForeignKeyConstraint(['observation_id','source_digest','reviewed_by','review_decision'],
            ['wildfire_review_decisions.observation_id','wildfire_review_decisions.source_digest',
             'wildfire_review_decisions.reviewed_by','wildfire_review_decisions.decision']),
        sa.ForeignKeyConstraint(['organization_id','unit_id','opened_by'],
            ['forest_incident_grants.organization_id','forest_incident_grants.unit_id','forest_incident_grants.user_id']),
        sa.CheckConstraint("review_decision='SIMULATED_FIRE_SUPPORTED'",name='ck_incident_supported'),
        sa.CheckConstraint('opened_by<>submitted_by AND opened_by<>reviewed_by AND reviewed_by<>submitted_by',
                           name='ck_incident_separation'),
        sa.CheckConstraint('simulated=true AND length(source_digest)=64 AND length(reason) BETWEEN 1 AND 1000',
                           name='ck_incident_simulation'),
    )
    if dialect=='postgresql':
        op.execute("""CREATE FUNCTION public.aranya_guard_synthetic_incidents()
            RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $$
            BEGIN RAISE EXCEPTION 'Protected synthetic incident' USING ERRCODE='23514'; END; $$""")
        op.execute('CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.wildfire_synthetic_incidents FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_synthetic_incidents()')
        op.execute('CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.wildfire_synthetic_incidents FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_synthetic_incidents()')
    else:
        for action in ('UPDATE','DELETE'):
            op.execute(f"""CREATE TRIGGER aranya_incident_{action.lower()} BEFORE {action} ON {TABLE}
                BEGIN SELECT RAISE(ABORT,'Protected synthetic incident'); END""")


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
