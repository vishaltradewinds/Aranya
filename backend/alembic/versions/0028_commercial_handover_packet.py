"""Immutable handover evidence packet and counterparty acknowledgement."""
from alembic import op
import sqlalchemy as sa

revision='0028_commercial_handover_packet'
down_revision='0027_commercial_outcome_manifest'
branch_labels=None
depends_on=None

def upgrade():
    dialect=op.get_bind().dialect.name
    if dialect not in ('postgresql','sqlite'):
        raise RuntimeError('Unsupported handover packet dialect')
    op.create_table('commercial_handover_packets',
        sa.Column('handover_id',sa.String(40),sa.ForeignKey('commercial_handover_scope.handover_id'),primary_key=True),
        sa.Column('packet',sa.JSON(),nullable=False),
        sa.Column('packet_digest',sa.String(64),nullable=False),
        sa.CheckConstraint('length(packet_digest)=64',name='ck_handover_packet_digest'))
    op.create_table('commercial_handover_acknowledgements',
        sa.Column('handover_id',sa.String(40),sa.ForeignKey('commercial_handover_packets.handover_id'),primary_key=True),
        sa.Column('recipient_id',sa.String(40),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('packet_digest',sa.String(64),nullable=False),
        sa.Column('note',sa.String(1000),nullable=True),
        sa.Column('recorded_at',sa.DateTime(timezone=True),nullable=False),
        sa.CheckConstraint('length(packet_digest)=64',name='ck_handover_ack_digest'))
    for table in ('commercial_handover_packets','commercial_handover_acknowledgements'):
        if dialect=='postgresql':
            op.execute(f"""CREATE FUNCTION public.aranya_guard_{table}()
                RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $$
                BEGIN RAISE EXCEPTION 'Protected handover record' USING ERRCODE='23514'; END; $$""")
            op.execute(f'CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.{table} FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_{table}()')
            op.execute(f'CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.{table} FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_{table}()')
        else:
            for action in ('UPDATE','DELETE'):
                op.execute(f"""CREATE TRIGGER aranya_{table}_{action.lower()} BEFORE {action} ON {table}
                    BEGIN SELECT RAISE(ABORT,'Protected handover record'); END""")

def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
