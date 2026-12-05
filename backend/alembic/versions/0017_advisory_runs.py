"""Append-only simulation advisory execution receipts; no runtime grants."""
from alembic import op
import sqlalchemy as sa

revision = '0017_advisory_runs'
down_revision = '0016_gateway_read_grants'
branch_labels = None
depends_on = None

TABLE = 'forest_advisory_runs'


def upgrade():
    dialect = op.get_bind().dialect.name
    if dialect not in ('sqlite', 'postgresql'):
        raise RuntimeError('Unsupported advisory ledger dialect')
    op.create_table(
        TABLE,
        sa.Column('organization_id', sa.String(40), primary_key=True),
        sa.Column('unit_id', sa.String(40), primary_key=True),
        sa.Column('set_id', sa.String(36), primary_key=True),
        sa.Column('actor_id', sa.String(40), primary_key=True),
        sa.Column('run', sa.String(20), primary_key=True),
        sa.Column('algorithm', sa.String(64), primary_key=True),
        sa.Column('source_sha256', sa.String(64), primary_key=True),
        sa.Column('report_sha256', sa.String(64), nullable=False),
        sa.Column('report_json', sa.Text(), nullable=False),
        sa.Column('recorded_at', sa.String(40), nullable=False),
        sa.Column('state', sa.String(24), nullable=False),
        sa.ForeignKeyConstraint(
            ['organization_id', 'unit_id', 'set_id', 'actor_id'],
            ['forest_asu_set_grants.organization_id', 'forest_asu_set_grants.unit_id',
             'forest_asu_set_grants.set_id', 'forest_asu_set_grants.user_id']),
        sa.CheckConstraint("state = 'VERIFIED_SIMULATION'", name='ck_advisory_simulation'),
        sa.CheckConstraint('length(source_sha256)=64 AND length(report_sha256)=64',
                           name='ck_advisory_digest_length'),
        sa.CheckConstraint('length(report_json) BETWEEN 2 AND 16384',
                           name='ck_advisory_report_length'),
        sa.CheckConstraint('length(run) BETWEEN 1 AND 20', name='ck_advisory_run_length'),
    )
    if dialect == 'postgresql':
        op.execute("""CREATE FUNCTION public.aranya_guard_forest_advisory_runs()
            RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $$
            BEGIN RAISE EXCEPTION 'Protected advisory receipt' USING ERRCODE='23514'; END; $$""")
        op.execute('CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.forest_advisory_runs FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_forest_advisory_runs()')
        op.execute('CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.forest_advisory_runs FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_forest_advisory_runs()')
    else:
        for action in ('UPDATE', 'DELETE'):
            op.execute(f"""CREATE TRIGGER aranya_advisory_{action.lower()} BEFORE {action} ON {TABLE}
                BEGIN SELECT RAISE(ABORT,'Protected advisory receipt'); END""")


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
