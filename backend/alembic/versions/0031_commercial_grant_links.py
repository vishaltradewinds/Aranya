"""Additive historical documentary grant linkage; no backfill or authority."""
from alembic import op
import sqlalchemy as sa
revision="0031_commercial_grant_links"
down_revision="0030_commercial_review_grants"
branch_labels=None
depends_on=None
TABLE="commercial_review_grant_documentary_links"

def upgrade():
    dialect=op.get_bind().dialect.name
    if dialect not in ("postgresql","sqlite"):
        raise RuntimeError("Unsupported documentary linkage dialect")
    # Unique indexes are valid FK parent keys in both supported dialects;
    # preserve populated immutable tables without a SQLite batch rebuild.
    op.create_index("uq_crg_review_binding","commercial_outcome_reviews",
                    ["outcome_id","task_id","reviewer_id","authority_ref"],unique=True)
    op.create_index("uq_crg_issue_binding","commercial_review_grant_requests",
                    ["id","action","authority_ref"],unique=True)
    op.create_table(TABLE,
        sa.Column("outcome_id",sa.String(40),primary_key=True),
        sa.Column("task_id",sa.String(40),nullable=False),
        sa.Column("reviewer_id",sa.String(40),nullable=False),
        sa.Column("authority_ref",sa.String(500),nullable=False),
        sa.Column("request_id",sa.String(40),nullable=False),
        sa.Column("grant_action",sa.String(16),nullable=False,server_default="ISSUE"),
        sa.Column("grant_version",sa.BigInteger,nullable=False),
        sa.Column("grant_digest",sa.String(64),nullable=False),
        sa.CheckConstraint("grant_action='ISSUE' AND grant_version BETWEEN 1 AND 2147483647 AND length(grant_digest)=64",name="ck_crg_documentary_issue"),
        sa.ForeignKeyConstraint(["outcome_id","task_id","reviewer_id","authority_ref"],
            ["commercial_outcome_reviews."+x for x in ("outcome_id","task_id","reviewer_id","authority_ref")],name="fk_crg_documentary_review"),
        sa.ForeignKeyConstraint(["request_id","grant_action","authority_ref"],
            ["commercial_review_grant_requests."+x for x in ("id","action","authority_ref")],name="fk_crg_documentary_issue"),
        sa.ForeignKeyConstraint(["request_id","task_id","reviewer_id","grant_version","grant_digest"],
            ["commercial_review_grant_receipts."+x for x in ("request_id","task_id","reviewer_id","after_version","after_digest")],name="fk_crg_documentary_receipt"))
    if dialect=="postgresql":
        op.execute(f"CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.{TABLE} FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_commercial_review_grant_receipts()")
        op.execute(f"CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.{TABLE} FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_commercial_review_grant_receipts()")
        op.execute(f"REVOKE ALL ON public.{TABLE} FROM PUBLIC")
    else:
        for action in ("UPDATE","DELETE"):
            op.execute(f"CREATE TRIGGER aranya_{TABLE}_{action.lower()} BEFORE {action} ON {TABLE} BEGIN SELECT RAISE(ABORT,'Protected documentary grant linkage'); END")

def downgrade():
    raise RuntimeError("Destructive rollback is disabled; use approved recovery.")
