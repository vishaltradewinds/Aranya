"""Explicit workflow and handover authority; no historical backfill."""
from alembic import op
import sqlalchemy as sa

revision='0025_commercial_work_scope'
down_revision='0024_commercial_lot_scope'
branch_labels=None
depends_on=None
TABLES=('commercial_journey_scope','commercial_handover_scope')

def upgrade():
    dialect=op.get_bind().dialect.name
    if dialect not in ('postgresql','sqlite'):
        raise RuntimeError('Unsupported workflow scope dialect')
    op.create_table(TABLES[0],
        sa.Column('journey_id',sa.String(40),sa.ForeignKey('journeys.id'),primary_key=True),
        sa.Column('organization_id',sa.String(40),sa.ForeignKey('organizations.id'),nullable=False),
        sa.Column('owner_id',sa.String(40),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False))
    op.create_table(TABLES[1],
        sa.Column('handover_id',sa.String(40),sa.ForeignKey('handovers.id'),primary_key=True),
        sa.Column('task_id',sa.String(40),sa.ForeignKey('work_tasks.id'),nullable=False,unique=True),
        sa.Column('journey_id',sa.String(40),sa.ForeignKey('commercial_journey_scope.journey_id'),nullable=False),
        sa.Column('organization_id',sa.String(40),sa.ForeignKey('organizations.id'),nullable=False),
        sa.Column('sender_id',sa.String(40),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('recipient_id',sa.String(40),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
        sa.CheckConstraint('sender_id<>recipient_id',name='ck_handover_distinct_parties'))
    for table in TABLES:
        if dialect=='postgresql':
            op.execute(f"""CREATE FUNCTION public.aranya_guard_{table}()
                RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $$
                BEGIN RAISE EXCEPTION 'Protected commercial workflow scope' USING ERRCODE='23514'; END; $$""")
            op.execute(f'CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.{table} FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_{table}()')
            op.execute(f'CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.{table} FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_{table}()')
        else:
            for action in ('UPDATE','DELETE'):
                op.execute(f"""CREATE TRIGGER aranya_{table}_{action.lower()} BEFORE {action} ON {table}
                    BEGIN SELECT RAISE(ABORT,'Protected commercial workflow scope'); END""")

def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
