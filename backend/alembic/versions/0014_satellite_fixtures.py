"""Scoped, immutable synthetic satellite source files; no live FSI feeds."""
from alembic import op
import sqlalchemy as sa

revision = '0014_satellite_fixtures'
down_revision = '0013_evidence_guards'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('forest_fsi_grants',
        sa.Column('organization_id',sa.String(40),primary_key=True),
        sa.Column('unit_id',sa.String(40),primary_key=True),
        sa.Column('set_id',sa.String(36),primary_key=True),
        sa.Column('user_id',sa.String(40),primary_key=True),
        sa.Column('can_import',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.Column('can_read',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id','set_id','user_id'],['forest_asu_set_grants.organization_id','forest_asu_set_grants.unit_id','forest_asu_set_grants.set_id','forest_asu_set_grants.user_id']))
    op.create_table('forest_satellite_fixtures',
        sa.Column('organization_id',sa.String(40),primary_key=True),
        sa.Column('unit_id',sa.String(40),primary_key=True),
        sa.Column('set_id',sa.String(36),primary_key=True),
        sa.Column('sha256',sa.String(64),primary_key=True),
        sa.Column('submitted_by',sa.String(40),nullable=False),
        sa.Column('source_bytes',sa.LargeBinary(),nullable=False),
        sa.Column('alert_count',sa.Integer(),nullable=False),
        sa.Column('received_at',sa.String(40),nullable=False),
        sa.ForeignKeyConstraint(['organization_id','unit_id','set_id','submitted_by'],['forest_fsi_grants.organization_id','forest_fsi_grants.unit_id','forest_fsi_grants.set_id','forest_fsi_grants.user_id']),
        sa.CheckConstraint('length(sha256)=64 AND length(source_bytes) BETWEEN 1 AND 65536 AND alert_count BETWEEN 1 AND 100'))
    dialect=op.get_bind().dialect.name
    if dialect=='postgresql':
        op.execute("""CREATE FUNCTION public.aranya_guard_satellite_fixture() RETURNS trigger
            LANGUAGE plpgsql SET search_path=pg_catalog AS $$ BEGIN
            RAISE EXCEPTION 'Protected satellite fixture' USING ERRCODE='23514'; END; $$""")
        op.execute('CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.forest_satellite_fixtures FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_satellite_fixture()')
        op.execute('CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.forest_satellite_fixtures FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_satellite_fixture()')
    elif dialect=='sqlite':
        for action in ('UPDATE','DELETE'):
            op.execute(f"CREATE TRIGGER aranya_satellite_{action.lower()} BEFORE {action} ON forest_satellite_fixtures BEGIN SELECT RAISE(ABORT,'Protected satellite fixture'); END")
    else:
        raise RuntimeError('Unsupported satellite fixture dialect')


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
