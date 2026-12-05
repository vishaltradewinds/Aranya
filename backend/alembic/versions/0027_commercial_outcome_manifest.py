"""Immutable multi-object outcome manifest; historical single-object reviews retained."""
from alembic import op
import sqlalchemy as sa
revision='0027_commercial_outcome_manifest'
down_revision='0026_commercial_task_evidence'
branch_labels=None
depends_on=None

def upgrade():
    dialect=op.get_bind().dialect.name
    if dialect not in ('postgresql','sqlite'):
        raise RuntimeError('Unsupported outcome manifest dialect')
    op.create_table('commercial_outcome_manifests',
        sa.Column('outcome_id',sa.String(40),sa.ForeignKey('work_outcomes.id'),primary_key=True),
        sa.Column('task_id',sa.String(40),sa.ForeignKey('work_tasks.id'),nullable=False),
        sa.Column('manifest',sa.JSON(),nullable=False),
        sa.Column('manifest_digest',sa.String(64),nullable=False),
        sa.CheckConstraint('length(manifest_digest)=64',name='ck_outcome_manifest_digest'))
    if dialect=='postgresql':
        op.execute("""CREATE FUNCTION public.aranya_guard_commercial_outcome_manifests()
            RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $$
            BEGIN RAISE EXCEPTION 'Protected commercial outcome manifest' USING ERRCODE='23514'; END; $$""")
        op.execute('CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.commercial_outcome_manifests FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_commercial_outcome_manifests()')
        op.execute('CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.commercial_outcome_manifests FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_commercial_outcome_manifests()')
    else:
        for action in ('UPDATE','DELETE'):
            op.execute(f"""CREATE TRIGGER aranya_outcome_manifest_{action.lower()} BEFORE {action} ON commercial_outcome_manifests
                BEGIN SELECT RAISE(ABORT,'Protected commercial outcome manifest'); END""")

def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
