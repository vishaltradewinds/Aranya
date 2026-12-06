"""Additive commercial identity persistence; no grants, bootstrap, or activation."""
from alembic import op
import sqlalchemy as sa

revision = '0029_commercial_identity'
down_revision = '0028_commercial_handover_packet'
branch_labels = None
depends_on = None


def identity_metadata(metadata=None):
    # Frozen migration definitions. Keep ORM parity independently tested.
    m = sa.MetaData() if metadata is None else metadata
    if metadata is None:
        sa.Table('users', m, sa.Column('id', sa.String(40), primary_key=True))
        sa.Table('organizations', m, sa.Column('id', sa.String(40), primary_key=True))
    def table(name, *columns):
        return sa.Table('commercial_identity_' + name, m, *columns)
    def uid(name, **kw):
        return sa.Column(name, sa.String(40), sa.ForeignKey('users.id'), **kw)
    def org():
        return sa.Column('organization_id', sa.String(40), sa.ForeignKey('organizations.id'), nullable=False)
    def ref():
        return sa.Column('authority_ref', sa.String(500), nullable=False)
    def ts(name, **kw):
        return sa.Column(name, sa.DateTime(timezone=True), nullable=False, **kw)
    def digest(name):
        return sa.Column(name, sa.String(64), nullable=False)
    def req(**kw):
        return sa.Column('request_id', sa.String(40), sa.ForeignKey('commercial_identity_requests.id'), **kw)
    table('epochs', uid('user_id', primary_key=True), sa.Column('epoch', sa.BigInteger, nullable=False),
          sa.CheckConstraint('epoch >= 0 AND epoch <= 2147483647', name='ck_ci_epoch_range'))
    table('authorities', sa.Column('id', sa.String(40), primary_key=True), uid('user_id', nullable=False), org(), ref(),
          sa.Column('scope', sa.String(40), nullable=False), ts('valid_from'), ts('valid_until'),
          sa.Column('active', sa.Boolean, nullable=False, server_default=sa.false()),
          sa.CheckConstraint("scope IN ('INVITE','ACTIVATE','REVOKE') AND valid_until > valid_from AND length(authority_ref) BETWEEN 1 AND 500", name='ck_ci_authority_scope'),
          sa.UniqueConstraint('user_id','organization_id','scope','authority_ref',name='uq_ci_authority'))
    table('requests', sa.Column('id', sa.String(40), primary_key=True), org(), uid('initiator_id', nullable=False),
          sa.Column('target_id', sa.String(40), nullable=False), sa.Column('action', sa.String(16), nullable=False),
          sa.Column('target_role', sa.String(50), nullable=True), sa.Column('expected_epoch', sa.BigInteger, nullable=True),
          sa.Column('identity_binding', sa.String(64), nullable=True), ref(), digest('request_digest'),
          ts('created_at'), ts('expires_at'),
          sa.UniqueConstraint('id','request_digest',name='uq_ci_request_digest'),
          sa.CheckConstraint("target_id <> initiator_id AND length(request_digest)=64 AND expires_at>created_at AND length(authority_ref) BETWEEN 1 AND 500",name='ck_ci_request_binding'),
          sa.CheckConstraint("(action='INVITE' AND expected_epoch IS NULL AND identity_binding IS NOT NULL AND length(identity_binding)=64 AND target_role IN ('PRODUCER','FPO','AGGREGATOR','PROCESSOR','BUYER','TRANSPORTER','WAREHOUSE','RESEARCH') AND target_role IS NOT NULL) OR (action IN ('ACTIVATE','REVOKE') AND expected_epoch IS NOT NULL AND expected_epoch>=0 AND expected_epoch<2147483647 AND target_role IS NULL AND identity_binding IS NULL)", name='ck_ci_request_action'))
    table('approvals', req(primary_key=True), uid('approver_id', nullable=False), digest('request_digest'), ts('approved_at'),
          sa.ForeignKeyConstraint(['request_id','request_digest'],['commercial_identity_requests.id','commercial_identity_requests.request_digest'],name='fk_ci_approval_digest'))
    table('execution_receipts', req(primary_key=True), uid('target_id', nullable=False), digest('request_digest'), digest('result_digest'),
          sa.Column('before_epoch', sa.BigInteger, nullable=True), sa.Column('after_epoch', sa.BigInteger, nullable=False), ts('executed_at'),
          sa.ForeignKeyConstraint(['request_id','request_digest'],['commercial_identity_requests.id','commercial_identity_requests.request_digest'],name='fk_ci_receipt_digest'),
          sa.ForeignKeyConstraint(['request_id'],['commercial_identity_approvals.request_id'],name='fk_ci_receipt_approval'),
          sa.CheckConstraint('length(result_digest)=64 AND after_epoch BETWEEN 0 AND 2147483647 AND ((before_epoch IS NULL AND after_epoch=0) OR (before_epoch IS NOT NULL AND before_epoch>=0 AND after_epoch=before_epoch+1))',name='ck_ci_receipt_epoch'))
    table('bindings', uid('user_id', primary_key=True), digest('binding'), req(nullable=False), ts('bound_at'),
          sa.UniqueConstraint('binding',name='uq_ci_binding'), sa.UniqueConstraint('request_id',name='uq_ci_binding_request'),
          sa.CheckConstraint('length(binding)=64',name='ck_ci_binding_length'))
    table('enrollment_proofs', req(primary_key=True), digest('binding'), sa.Column('provider_reference',sa.String(500),nullable=False),
          ts('verified_at'), ts('valid_until'), sa.Column('revoked',sa.Boolean,nullable=False,server_default=sa.false()),
          sa.CheckConstraint('length(binding)=64 AND length(provider_reference) BETWEEN 1 AND 500 AND valid_until>verified_at',name='ck_ci_proof'))
    return m

IMMUTABLE = ('requests','approvals','execution_receipts','bindings')


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name not in ('postgresql','sqlite'):
        raise RuntimeError('Unsupported identity schema dialect')
    m = identity_metadata()
    m.create_all(bind, tables=[t for t in m.sorted_tables if t.name.startswith('commercial_identity_')],checkfirst=False)
    for suffix in IMMUTABLE:
        table = 'commercial_identity_' + suffix
        if bind.dialect.name == 'postgresql':
            op.execute(f"""CREATE FUNCTION public.aranya_guard_{table}() RETURNS trigger
                LANGUAGE plpgsql SET search_path=pg_catalog AS $identity_guard$
                BEGIN RAISE EXCEPTION 'Protected identity record' USING ERRCODE='23514'; END; $identity_guard$""")
            op.execute(f'CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.{table} FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_{table}()')
            op.execute(f'CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.{table} FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_{table}()')
        else:
            for action in ('UPDATE','DELETE'):
                op.execute(f"CREATE TRIGGER aranya_{table}_{action.lower()} BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT,'Protected identity record'); END")


def downgrade():
    raise RuntimeError('Destructive rollback is disabled; use approved recovery.')
