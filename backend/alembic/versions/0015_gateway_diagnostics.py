"""Dedicated synthetic gateway credential authority and append-only receipts."""
from alembic import op
import sqlalchemy as sa

revision='0015_gateway_diagnostics'
down_revision='0014_satellite_fixtures'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('forest_gateway_grants',
        sa.Column('organization_id',sa.String(40),primary_key=True),
        sa.Column('unit_id',sa.String(40),primary_key=True),
        sa.Column('set_id',sa.String(36),primary_key=True),
        sa.Column('user_id',sa.String(40),primary_key=True),
        sa.Column('action',sa.String(12),primary_key=True),
        sa.Column('active',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.ForeignKeyConstraint(['organization_id','unit_id','set_id','user_id'],
            ['forest_asu_set_grants.organization_id','forest_asu_set_grants.unit_id','forest_asu_set_grants.set_id','forest_asu_set_grants.user_id']),
        sa.CheckConstraint("action IN ('REGISTER','APPROVE','REVOKE','SUBMIT')"))
    op.create_table('forest_gateway_keys',
        sa.Column('key_id',sa.String(36),primary_key=True),
        sa.Column('organization_id',sa.String(40),nullable=False),
        sa.Column('unit_id',sa.String(40),nullable=False),
        sa.Column('set_id',sa.String(36),nullable=False),
        sa.Column('operator_id',sa.String(40),nullable=False),
        sa.Column('gateway_id',sa.String(40),nullable=False),
        sa.Column('public_key_hex',sa.String(64),nullable=False,unique=True),
        sa.Column('binding_sha256',sa.String(64),nullable=False),
        sa.Column('registered_by',sa.String(40),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('registered_at',sa.String(40),nullable=False),
        sa.Column('approved_by',sa.String(40),sa.ForeignKey('users.id')),
        sa.Column('approved_at',sa.String(40)),
        sa.Column('revoked_by',sa.String(40),sa.ForeignKey('users.id')),
        sa.Column('revoked_at',sa.String(40)),
        sa.ForeignKeyConstraint(['organization_id','unit_id','set_id','operator_id'],
            ['forest_asu_set_grants.organization_id','forest_asu_set_grants.unit_id','forest_asu_set_grants.set_id','forest_asu_set_grants.user_id']),
        sa.CheckConstraint('length(public_key_hex)=64 AND length(binding_sha256)=64'),
        sa.CheckConstraint('approved_by IS NULL OR approved_by<>registered_by'),
        sa.CheckConstraint('(approved_by IS NULL)=(approved_at IS NULL)'),
        sa.CheckConstraint('(revoked_by IS NULL)=(revoked_at IS NULL)'))
    op.create_table('forest_gateway_diagnostic_receipts',
        sa.Column('key_id',sa.String(36),sa.ForeignKey('forest_gateway_keys.key_id'),primary_key=True),
        sa.Column('run',sa.String(40),primary_key=True),
        sa.Column('sequence',sa.Integer(),primary_key=True),
        sa.Column('payload_hex',sa.Text(),nullable=False),
        sa.Column('signature_hex',sa.String(128),nullable=False),
        sa.Column('payload_sha256',sa.String(64),nullable=False),
        sa.Column('capture_sha256',sa.String(64),nullable=False),
        sa.Column('received_at',sa.String(40),nullable=False),
        sa.CheckConstraint('sequence BETWEEN 1 AND 10000 AND length(payload_hex) BETWEEN 2 AND 135168'),
        sa.CheckConstraint('length(signature_hex)=128 AND length(payload_sha256)=64 AND length(capture_sha256)=64'))
    dialect=op.get_bind().dialect.name
    if dialect not in ('sqlite','postgresql'):
        raise RuntimeError('Unsupported gateway authority dialect')
    eq='IS NOT DISTINCT FROM' if dialect=='postgresql' else 'IS'
    immutable=('key_id','organization_id','unit_id','set_id','operator_id','gateway_id',
        'public_key_hex','binding_sha256','registered_by','registered_at')
    same=' AND '.join(f'NEW.{k} {eq} OLD.{k}' for k in immutable)
    approval=f"""OLD.approved_by IS NULL AND OLD.revoked_by IS NULL
        AND NEW.approved_by IS NOT NULL AND NEW.approved_at IS NOT NULL
        AND NEW.revoked_by IS NULL AND NEW.revoked_at IS NULL"""
    revocation=f"""OLD.revoked_by IS NULL AND NEW.revoked_by IS NOT NULL AND NEW.revoked_at IS NOT NULL
        AND NEW.approved_by {eq} OLD.approved_by AND NEW.approved_at {eq} OLD.approved_at"""
    for table,condition in [('forest_gateway_keys',f'({same}) AND (({approval}) OR ({revocation}))'),
        ('forest_gateway_diagnostic_receipts','FALSE')]:
        if dialect=='postgresql':
            fn='aranya_guard_'+table
            op.execute(f"""CREATE FUNCTION public.{fn}() RETURNS trigger
                LANGUAGE plpgsql SET search_path=pg_catalog AS $$ BEGIN
                IF TG_OP='UPDATE' THEN IF ({condition}) IS TRUE THEN RETURN NEW; END IF; END IF;
                RAISE EXCEPTION 'Protected gateway evidence' USING ERRCODE='23514'; END; $$""")
            op.execute(f'CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.{table} FOR EACH ROW EXECUTE FUNCTION public.{fn}()')
            op.execute(f'CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.{table} FOR EACH STATEMENT EXECUTE FUNCTION public.{fn}()')
        else:
            op.execute(f"""CREATE TRIGGER aranya_{table}_update BEFORE UPDATE ON {table}
                WHEN ({condition}) IS NOT TRUE BEGIN SELECT RAISE(ABORT,'Protected gateway evidence'); END""")
            op.execute(f"""CREATE TRIGGER aranya_{table}_delete BEFORE DELETE ON {table}
                BEGIN SELECT RAISE(ABORT,'Protected gateway evidence'); END""")

def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
