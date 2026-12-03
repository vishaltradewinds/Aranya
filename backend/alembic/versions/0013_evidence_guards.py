"""Protect canonical synthetic evidence and permit only narrow lifecycle updates."""
from alembic import op

revision = '0013_evidence_guards'
down_revision = '0012_synthetic_spatial'
branch_labels = None
depends_on = None

APPEND_ONLY = ('wildfire_observations', 'wildfire_review_decisions', 'forest_dossier_reviews')
FIELDS = {
    'virtual_signed_events': ('key_id','run','sequence','payload_hex','signature_hex','payload_sha256','received_at'),
    'forest_deployment_dossiers': ('organization_id','unit_id','id','submitted_by','request_key','payload','digest','created_at'),
    'virtual_device_keys': ('id','organization_id','unit_id','set_id','actor_id','device','public_key_hex'),
}
TABLES = APPEND_ONLY + tuple(FIELDS)


def condition(table, dialect):
    if table in APPEND_ONLY:
        return 'FALSE'
    eq = 'IS NOT DISTINCT FROM' if dialect == 'postgresql' else 'IS'
    same = ' AND '.join(f'NEW.{name} {eq} OLD.{name}' for name in FIELDS[table])
    if table == 'virtual_signed_events':
        scope = 'public.' if dialect == 'postgresql' else ''
        link = f'''OLD.observation_id IS NULL AND NEW.observation_id IS NOT NULL AND EXISTS (
            SELECT 1 FROM {scope}wildfire_observations o JOIN {scope}virtual_device_keys k ON k.id=OLD.key_id
            WHERE o.id=NEW.observation_id AND o.organization_id=k.organization_id AND o.unit_id=k.unit_id
            AND o.submitted_by=k.actor_id AND o.simulated=true
            AND o.client_event_id=('signed:' || OLD.key_id || ':' || OLD.run || ':' || CAST(OLD.sequence AS text)))'''
        return f'({same}) AND ({link})'
    if table == 'forest_deployment_dossiers':
        return f'({same}) AND OLD.review_requested_at IS NULL AND NEW.review_requested_at IS NOT NULL AND length(NEW.review_requested_at)>0'
    return same  # Only active may change. Authorization is still application-controlled.


def upgrade():
    dialect = op.get_bind().dialect.name
    if dialect not in ('postgresql','sqlite'):
        raise RuntimeError('Unsupported evidence guard dialect')
    for table in TABLES:
        guard = condition(table,dialect)
        if dialect == 'postgresql':
            function = 'aranya_guard_'+table
            op.execute(f'''CREATE FUNCTION public.{function}() RETURNS trigger
                LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
                BEGIN
                    IF TG_OP = 'UPDATE' THEN
                        IF ({guard}) IS TRUE THEN RETURN NEW; END IF;
                    END IF;
                    RAISE EXCEPTION 'Protected evidence or binding' USING ERRCODE='23514';
                END; $$''')
            op.execute(f'''CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.{table}
                FOR EACH ROW EXECUTE FUNCTION public.{function}()''')
            op.execute(f'''CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.{table}
                FOR EACH STATEMENT EXECUTE FUNCTION public.{function}()''')
        else:
            op.execute(f'''CREATE TRIGGER aranya_{table}_update BEFORE UPDATE ON {table}
                WHEN ({guard}) IS NOT TRUE BEGIN SELECT RAISE(ABORT,'Protected evidence or binding'); END''')
            op.execute(f'''CREATE TRIGGER aranya_{table}_delete BEFORE DELETE ON {table}
                BEGIN SELECT RAISE(ABORT,'Protected evidence or binding'); END''')


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
