"""Bounded synthetic response assignment; no operational dispatch authority."""
from alembic import op
import sqlalchemy as sa

revision='0020_response_assignment'
down_revision='0019_incident_opening'
branch_labels=None
depends_on=None
TABLE='wildfire_synthetic_responses'

def upgrade():
    dialect=op.get_bind().dialect.name
    if dialect not in ('sqlite','postgresql'):
        raise RuntimeError('Unsupported response ledger dialect')
    op.create_table('forest_response_grants',
        sa.Column('organization_id',sa.String(40),primary_key=True),
        sa.Column('unit_id',sa.String(40),primary_key=True),
        sa.Column('user_id',sa.String(40),primary_key=True),
        sa.Column('active',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id','user_id'],
          ['forest_context_grants.organization_id','forest_context_grants.unit_id','forest_context_grants.user_id']))
    op.create_index('uq_synthetic_incident_scope','wildfire_synthetic_incidents',
        ['observation_id','organization_id','unit_id','source_digest'],unique=True)
    op.create_table(TABLE,
        sa.Column('observation_id',sa.String(36),primary_key=True),
        sa.Column('organization_id',sa.String(40),nullable=False),
        sa.Column('unit_id',sa.String(40),nullable=False),
        sa.Column('source_digest',sa.String(64),nullable=False),
        sa.Column('assigned_by',sa.String(40),nullable=False),
        sa.Column('assigned_to',sa.String(40),nullable=False),
        sa.Column('assignment_kind',sa.String(40),nullable=False),
        sa.Column('reason',sa.String(1000),nullable=False),
        sa.Column('assigned_at',sa.String(40),nullable=False),
        sa.Column('simulated',sa.Boolean(),nullable=False),
        sa.ForeignKeyConstraint(['observation_id','organization_id','unit_id','source_digest'],
          ['wildfire_synthetic_incidents.observation_id','wildfire_synthetic_incidents.organization_id',
           'wildfire_synthetic_incidents.unit_id','wildfire_synthetic_incidents.source_digest']),
        sa.ForeignKeyConstraint(['organization_id','unit_id','assigned_by'],
          ['forest_response_grants.organization_id','forest_response_grants.unit_id','forest_response_grants.user_id']),
        sa.ForeignKeyConstraint(['organization_id','unit_id','assigned_to'],
          ['forest_context_grants.organization_id','forest_context_grants.unit_id','forest_context_grants.user_id']),
        sa.CheckConstraint("assignment_kind IN ('SYNTHETIC_FIELD_CHECK','SYNTHETIC_RESOURCE_REVIEW','SYNTHETIC_RECOVERY_REVIEW')",name='ck_response_kind'),
        sa.CheckConstraint('assigned_by<>assigned_to AND simulated=true AND length(source_digest)=64 AND length(reason) BETWEEN 1 AND 1000',
                           name='ck_response_boundary'))
    if dialect=='postgresql':
        op.execute("""CREATE FUNCTION public.aranya_guard_synthetic_responses()
            RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $$
            BEGIN RAISE EXCEPTION 'Protected synthetic response' USING ERRCODE='23514'; END; $$""")
        op.execute('CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.wildfire_synthetic_responses FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_synthetic_responses()')
        op.execute('CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.wildfire_synthetic_responses FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_synthetic_responses()')
    else:
        for action in ('UPDATE','DELETE'):
            op.execute(f"""CREATE TRIGGER aranya_response_{action.lower()} BEFORE {action} ON {TABLE}
                BEGIN SELECT RAISE(ABORT,'Protected synthetic response'); END""")

def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
