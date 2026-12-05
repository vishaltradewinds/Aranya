"""Explicit commercial lot ownership and bounded review grants; no legacy backfill."""
from alembic import op
import sqlalchemy as sa

revision='0024_commercial_lot_scope'
down_revision='0023_recovery_assessment'
branch_labels=None
depends_on=None

def upgrade():
    if op.get_bind().dialect.name not in ('postgresql','sqlite'):
        raise RuntimeError('Unsupported commercial scope dialect')
    op.create_table('commercial_lot_scope',
        sa.Column('lot_id',sa.String(40),sa.ForeignKey('lots.id'),primary_key=True),
        sa.Column('organization_id',sa.String(40),sa.ForeignKey('organizations.id'),nullable=False),
        sa.Column('owner_id',sa.String(40),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False))
    op.create_table('commercial_lot_review_grants',
        sa.Column('lot_id',sa.String(40),sa.ForeignKey('commercial_lot_scope.lot_id'),primary_key=True),
        sa.Column('reviewer_id',sa.String(40),sa.ForeignKey('users.id'),primary_key=True),
        sa.Column('reviewer_org_id',sa.String(40),sa.ForeignKey('organizations.id'),nullable=False),
        sa.Column('active',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.Column('authority_ref',sa.String(500),nullable=False),
        sa.CheckConstraint('length(authority_ref) BETWEEN 1 AND 500',name='ck_lot_review_authority_ref'))
    if op.get_bind().dialect.name=='postgresql':
        op.execute("""CREATE FUNCTION public.aranya_guard_commercial_lot_scope()
            RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $$
            BEGIN RAISE EXCEPTION 'Protected commercial lot scope' USING ERRCODE='23514'; END; $$""")
        op.execute('CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.commercial_lot_scope FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_commercial_lot_scope()')
        op.execute('CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.commercial_lot_scope FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_commercial_lot_scope()')
    else:
        for action in ('UPDATE','DELETE'):
            op.execute(f"""CREATE TRIGGER aranya_lot_scope_{action.lower()} BEFORE {action} ON commercial_lot_scope
                BEGIN SELECT RAISE(ABORT,'Protected commercial lot scope'); END""")

def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
