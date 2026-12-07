"""Additive frozen forest identity schema; no bootstrap, grants or activation."""
import sqlalchemy as sa
from alembic import op

revision = '0032_forest_identity'
down_revision = '0031_commercial_grant_links'
branch_labels = None
depends_on = None

PREFIX = "forest_identity_"
ROLES = "'FOREST_HEADQUARTERS','FOREST_SUPERVISOR','FOREST_FIELD','FOREST_CONTROL_ROOM','FOREST_IT','FOREST_SCIENCE'"
ACTIONS = "'ENROLL','REVOKE','REACTIVATE'"
MAX_EPOCH = 2147483647
IMMUTABLE = ("requests","approvals","receipts","bindings")


def identity_metadata():
    m = sa.MetaData()
    sa.Table("users",m,sa.Column("id",sa.String(40),primary_key=True))
    sa.Table("organizations",m,sa.Column("id",sa.String(40),primary_key=True))
    def table(name,*cols):
        return sa.Table(PREFIX+name,m,*cols)
    def ident(name,**kw):
        return sa.Column(name,sa.String(40),**kw)
    def user(name,**kw):
        return sa.Column(name,sa.String(40),sa.ForeignKey("users.id"),**kw)
    def org():
        return sa.Column("organization_id",sa.String(40),sa.ForeignKey("organizations.id"),nullable=False)
    def hashcol(name,**kw):
        return sa.Column(name,sa.String(64),**kw)
    def stamp(name):
        return sa.Column(name,sa.BigInteger,nullable=False)
    def ck(name,sql):
        return sa.CheckConstraint(sql,name="ck_fi_"+name)
    def uq(name,*cols):
        return sa.UniqueConstraint(*cols,name="uq_fi_"+name)
    def fk(name,local,remote,cols):
        return sa.ForeignKeyConstraint(local,[PREFIX+remote+"."+c for c in cols],name="fk_fi_"+name)
    table("authorities",ident("id",primary_key=True),user("actor_id",nullable=False),org(),
          sa.Column("action",sa.String(16),nullable=False),sa.Column("target_role",sa.String(50),nullable=False),
          sa.Column("function",sa.String(8),nullable=False),hashcol("delegation_evidence_sha256",nullable=False),
          stamp("valid_from"),stamp("valid_until"),sa.Column("active",sa.Boolean,nullable=False,server_default=sa.false()),
          ck("delegation",f"action IN ({ACTIONS}) AND target_role IN ({ROLES}) AND function IN ('REQUEST','APPROVE') AND valid_from>=0 AND valid_until>valid_from AND length(delegation_evidence_sha256)=64"),
          uq("authority_scope","id","actor_id","organization_id","action","target_role","function"))
    table("requests",ident("id",primary_key=True),org(),user("target_id",nullable=False),
          user("initiator_id",nullable=False),ident("initiator_authority_id",nullable=False),
          sa.Column("action",sa.String(16),nullable=False),sa.Column("target_role",sa.String(50),nullable=False),
          sa.Column("authority_function",sa.String(8),nullable=False,server_default="REQUEST"),
          sa.Column("expected_epoch",sa.BigInteger),hashcol("binding_sha256",nullable=False),
          hashcol("request_digest",nullable=False),stamp("created_at"),stamp("expires_at"),
          ck("request",f"target_id<>initiator_id AND action IN ({ACTIONS}) AND target_role IN ({ROLES}) AND authority_function='REQUEST' AND length(binding_sha256)=64 AND length(request_digest)=64 AND created_at>=0 AND expires_at>created_at AND expires_at-created_at<=900"),
          ck("request_epoch",f"(action='ENROLL' AND expected_epoch IS NULL) OR (action IN ('REVOKE','REACTIVATE') AND expected_epoch IS NOT NULL AND expected_epoch BETWEEN 0 AND {MAX_EPOCH-1})"),
          fk("request_authority",["initiator_authority_id","initiator_id","organization_id","action","target_role","authority_function"],"authorities",["id","actor_id","organization_id","action","target_role","function"]),
          uq("request_scope","id","organization_id","target_id","initiator_id","initiator_authority_id","action","target_role","request_digest"),
          uq("request_receipt","id","target_id","action","request_digest"),
          uq("request_binding","id","target_id","binding_sha256","action"))
    table("approvals",ident("request_id",primary_key=True),org(),user("target_id",nullable=False),
          user("initiator_id",nullable=False),ident("initiator_authority_id",nullable=False),
          user("approver_id",nullable=False),ident("authority_id",nullable=False),
          sa.Column("action",sa.String(16),nullable=False),sa.Column("target_role",sa.String(50),nullable=False),
          sa.Column("authority_function",sa.String(8),nullable=False,server_default="APPROVE"),
          hashcol("request_digest",nullable=False),stamp("approved_at"),
          ck("approval","approver_id<>initiator_id AND approver_id<>target_id AND authority_id<>initiator_authority_id AND authority_function='APPROVE' AND approved_at>=0"),
          fk("approval_request",["request_id","organization_id","target_id","initiator_id","initiator_authority_id","action","target_role","request_digest"],"requests",["id","organization_id","target_id","initiator_id","initiator_authority_id","action","target_role","request_digest"]),
          fk("approval_authority",["authority_id","approver_id","organization_id","action","target_role","authority_function"],"authorities",["id","actor_id","organization_id","action","target_role","function"]),
          uq("approval_digest","request_id","request_digest"))
    table("receipts",ident("request_id",primary_key=True),user("target_id",nullable=False),
          sa.Column("action",sa.String(16),nullable=False),hashcol("request_digest",nullable=False),
          hashcol("result_digest",nullable=False),sa.Column("before_epoch",sa.BigInteger),
          sa.Column("after_epoch",sa.BigInteger,nullable=False),stamp("executed_at"),
          ck("receipt",f"length(result_digest)=64 AND executed_at>=0 AND after_epoch BETWEEN 0 AND {MAX_EPOCH} AND ((action='ENROLL' AND before_epoch IS NULL AND after_epoch=0) OR (action IN ('REVOKE','REACTIVATE') AND before_epoch IS NOT NULL AND before_epoch>=0 AND after_epoch=before_epoch+1))"),
          fk("receipt_request",["request_id","target_id","action","request_digest"],"requests",["id","target_id","action","request_digest"]),
          fk("receipt_approval",["request_id","request_digest"],"approvals",["request_id","request_digest"]),
          uq("receipt_target_epoch","target_id","after_epoch"),
          uq("receipt_epoch_link","request_id","target_id","after_epoch"),
          uq("receipt_binding","request_id","target_id","action"))
    table("bindings",user("user_id",primary_key=True),hashcol("binding_sha256",nullable=False),
          ident("request_id",nullable=False),sa.Column("action",sa.String(16),nullable=False,server_default="ENROLL"),
          stamp("bound_at"),ck("binding","action='ENROLL' AND length(binding_sha256)=64 AND bound_at>=0"),
          uq("binding_unique","binding_sha256"),uq("binding_pair","user_id","binding_sha256"),
          fk("binding_request",["request_id","user_id","binding_sha256","action"],"requests",["id","target_id","binding_sha256","action"]),
          fk("binding_receipt",["request_id","user_id","action"],"receipts",["request_id","target_id","action"]))
    table("proofs",ident("request_id",primary_key=True),user("user_id",nullable=False),
          hashcol("binding_sha256",nullable=False),hashcol("provider_evidence_sha256",nullable=False),
          sa.Column("action",sa.String(16),nullable=False),stamp("verified_at"),stamp("valid_until"),
          sa.Column("revoked",sa.Boolean,nullable=False,server_default=sa.false()),
          ck("proof","action IN ('ENROLL','REACTIVATE') AND length(provider_evidence_sha256)=64 AND verified_at>=0 AND valid_until>verified_at"),
          fk("proof_request",["request_id","user_id","binding_sha256","action"],"requests",["id","target_id","binding_sha256","action"]))
    table("epochs",user("user_id",primary_key=True),sa.Column("epoch",sa.BigInteger,nullable=False),
          ident("last_request_id",nullable=False),hashcol("binding_sha256",nullable=False),
          ck("epoch",f"epoch BETWEEN 0 AND {MAX_EPOCH}"),
          fk("epoch_receipt",["last_request_id","user_id","epoch"],"receipts",["request_id","target_id","after_epoch"]),
          fk("epoch_binding",["user_id","binding_sha256"],"bindings",["user_id","binding_sha256"]))
    return m


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name not in ("postgresql","sqlite"):
        raise RuntimeError("Unsupported forest identity schema dialect")
    m=identity_metadata()
    m.create_all(bind,tables=[t for t in m.sorted_tables if t.name.startswith(PREFIX)],checkfirst=False)
    if bind.dialect.name=="postgresql":
        op.execute("""CREATE FUNCTION public.aranya_guard_forest_identity_record() RETURNS trigger
            LANGUAGE plpgsql SET search_path=pg_catalog AS $forest_identity$
            BEGIN RAISE EXCEPTION 'Protected forest identity record' USING ERRCODE='23514'; END; $forest_identity$""")
        op.execute("REVOKE ALL ON FUNCTION public.aranya_guard_forest_identity_record() FROM PUBLIC")
        for t in m.sorted_tables:
            if t.name.startswith(PREFIX):
                op.execute(f"REVOKE ALL ON public.{t.name} FROM PUBLIC")
    for suffix in IMMUTABLE:
        table=PREFIX+suffix
        if bind.dialect.name=="postgresql":
            op.execute(f"CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.{table} FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_forest_identity_record()")
            op.execute(f"CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.{table} FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_forest_identity_record()")
        else:
            for action in ("UPDATE","DELETE"):
                op.execute(f"CREATE TRIGGER aranya_{table}_{action.lower()} BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT,'Protected forest identity record'); END")


def downgrade():
    raise RuntimeError("Destructive rollback is disabled; use approved recovery.")
