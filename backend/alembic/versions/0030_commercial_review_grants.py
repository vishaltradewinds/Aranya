"""Additive canonical reviewer grant persistence. No bootstrap or authority."""
from alembic import op
revision="0030_commercial_review_grants"
down_revision="0029_commercial_identity"
branch_labels=None
depends_on=None
import sqlalchemy as sa

PREFIX="commercial_review_grant_"
IMMUTABLE=("requests","approvals","receipts")

def grant_metadata():
    m=sa.MetaData()
    # References to existing canonical relations, not new tables to migrate.
    for name in ("users","organizations","work_tasks"):
        sa.Table(name,m,sa.Column("id",sa.String(40),primary_key=True))
    sa.Table("commercial_task_review_grants",m,
        sa.Column("task_id",sa.String(40),primary_key=True),
        sa.Column("reviewer_id",sa.String(40),primary_key=True))
    def table(name,*columns):return sa.Table(PREFIX+name,m,*columns)
    def uid(name,**kw):return sa.Column(name,sa.String(40),sa.ForeignKey("users.id"),**kw)
    def org(name):return sa.Column(name,sa.String(40),sa.ForeignKey("organizations.id"),nullable=False)
    def task():return sa.Column("task_id",sa.String(40),sa.ForeignKey("work_tasks.id"),nullable=False)
    def digest(name):return sa.Column(name,sa.String(64),nullable=False)
    def stamp(name):return sa.Column(name,sa.DateTime(timezone=True),nullable=False)
    def ref():return sa.Column("authority_ref",sa.String(500),nullable=False)
    def req(**kw):return sa.Column("request_id",sa.String(40),sa.ForeignKey(PREFIX+"requests.id"),**kw)
    table("authorities",sa.Column("id",sa.String(40),primary_key=True),
        uid("actor_id",nullable=False),org("organization_id"),task(),sa.Column("action",sa.String(16),nullable=False),
        ref(),stamp("valid_from"),stamp("valid_until"),sa.Column("active",sa.Boolean,nullable=False,server_default=sa.false()),
        sa.CheckConstraint("action IN ('ISSUE','REVOKE') AND valid_until>valid_from AND length(trim(authority_ref)) BETWEEN 1 AND 500",name="ck_crg_authority"),
        sa.UniqueConstraint("actor_id","organization_id","task_id","action","authority_ref",name="uq_crg_authority"))
    table("requests",sa.Column("id",sa.String(40),primary_key=True),task(),org("task_org"),
        uid("reviewer_id",nullable=False),org("reviewer_org"),uid("initiator_id",nullable=False),
        sa.Column("action",sa.String(16),nullable=False),sa.Column("expected_version",sa.BigInteger,nullable=False),
        digest("expected_grant_digest"),ref(),stamp("created_at"),stamp("expires_at"),digest("request_digest"),
        sa.CheckConstraint("task_org<>reviewer_org AND initiator_id<>reviewer_id AND action IN ('ISSUE','REVOKE') AND expected_version BETWEEN 0 AND 2147483646 AND expires_at>created_at AND length(trim(authority_ref)) BETWEEN 1 AND 500 AND length(request_digest)=64 AND length(expected_grant_digest)=64",name="ck_crg_request"),
        sa.CheckConstraint("action<>'REVOKE' OR expected_version>0",name="ck_crg_revoke_version"),
        sa.UniqueConstraint("id","request_digest","reviewer_org","initiator_id","reviewer_id",name="uq_crg_approval_binding"),
        sa.UniqueConstraint("id","request_digest","task_id","reviewer_id","expected_version","expected_grant_digest",name="uq_crg_receipt_binding"))
    table("approvals",req(primary_key=True),digest("request_digest"),org("reviewer_org"),
        uid("initiator_id",nullable=False),uid("reviewer_id",nullable=False),uid("approver_id",nullable=False),stamp("approved_at"),
        sa.CheckConstraint("approver_id<>initiator_id AND approver_id<>reviewer_id",name="ck_crg_independent_approval"),
        sa.ForeignKeyConstraint(["request_id","request_digest","reviewer_org","initiator_id","reviewer_id"],
            [PREFIX+"requests."+c for c in ("id","request_digest","reviewer_org","initiator_id","reviewer_id")],name="fk_crg_exact_approval"),
        sa.UniqueConstraint("request_id","request_digest",name="uq_crg_approved_digest"))
    table("receipts",req(primary_key=True),digest("request_digest"),task(),uid("reviewer_id",nullable=False),
        sa.Column("before_version",sa.BigInteger,nullable=False),digest("before_digest"),
        sa.Column("after_version",sa.BigInteger,nullable=False),digest("after_digest"),stamp("executed_at"),
        sa.CheckConstraint("before_version BETWEEN 0 AND 2147483646 AND after_version=before_version+1 AND length(before_digest)=64 AND length(after_digest)=64",name="ck_crg_receipt_step"),
        sa.ForeignKeyConstraint(["request_id","request_digest","task_id","reviewer_id","before_version","before_digest"],
            [PREFIX+"requests."+c for c in ("id","request_digest","task_id","reviewer_id","expected_version","expected_grant_digest")],name="fk_crg_exact_receipt"),
        sa.ForeignKeyConstraint(["request_id","request_digest"],[PREFIX+"approvals.request_id",PREFIX+"approvals.request_digest"],name="fk_crg_receipt_approval"),
        sa.UniqueConstraint("task_id","reviewer_id","after_version",name="uq_crg_single_version"),
        sa.UniqueConstraint("request_id","task_id","reviewer_id","after_version","after_digest",name="uq_crg_version_binding"))
    table("versions",sa.Column("task_id",sa.String(40),primary_key=True),sa.Column("reviewer_id",sa.String(40),primary_key=True),
        sa.Column("version",sa.BigInteger,nullable=False),digest("grant_digest"),sa.Column("last_request_id",sa.String(40),nullable=False),
        sa.ForeignKeyConstraint(["task_id","reviewer_id"],["commercial_task_review_grants.task_id","commercial_task_review_grants.reviewer_id"],name="fk_crg_canonical_grant"),
        sa.ForeignKeyConstraint(["last_request_id","task_id","reviewer_id","version","grant_digest"],
            [PREFIX+"receipts."+c for c in ("request_id","task_id","reviewer_id","after_version","after_digest")],name="fk_crg_current_receipt"),
        sa.CheckConstraint("version BETWEEN 1 AND 2147483647 AND length(grant_digest)=64",name="ck_crg_version"))
    return m

def grant_tables(metadata):
    return [t for t in metadata.sorted_tables if t.name.startswith(PREFIX)]

def upgrade():
    c=op.get_bind()
    if c.dialect.name not in ("postgresql","sqlite"):
        raise RuntimeError("Unsupported reviewer grant dialect")
    m=grant_metadata()
    m.create_all(c,tables=grant_tables(m),checkfirst=False)
    for suffix in IMMUTABLE:
        table=PREFIX+suffix
        if c.dialect.name=="postgresql":
            fn="public.aranya_guard_"+table
            op.execute(f"""CREATE FUNCTION {fn}() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $guard$
                BEGIN RAISE EXCEPTION 'Protected reviewer grant decision' USING ERRCODE='23514'; END $guard$""")
            op.execute(f"CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.{table} FOR EACH ROW EXECUTE FUNCTION {fn}()")
            op.execute(f"CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.{table} FOR EACH STATEMENT EXECUTE FUNCTION {fn}()")
            op.execute(f"REVOKE ALL ON FUNCTION {fn}() FROM PUBLIC")
        else:
            for action in ("UPDATE","DELETE"):
                op.execute(f"CREATE TRIGGER aranya_{table}_{action.lower()} BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT,'Protected reviewer grant decision'); END")
    if c.dialect.name=="postgresql":
        for table in grant_tables(m):
            op.execute(f"REVOKE ALL ON public.{table.name} FROM PUBLIC")

def downgrade():
    raise RuntimeError("Destructive rollback is disabled; use approved recovery.")
