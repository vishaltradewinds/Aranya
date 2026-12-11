"""Uninstalled revision candidate for historical governed documentary linkage.

The existing documentary review and executed grant receipt remain authoritative.
Reference contract retained for regression comparison; no backfill or runtime mount.
"""
import sqlalchemy as sa

TABLE="commercial_review_grant_documentary_links"

def candidate_metadata():
    m=sa.MetaData()
    # Reference shapes only. These are not proposed replacement tables.
    sa.Table("commercial_outcome_reviews",m,
        sa.Column("outcome_id",sa.String(40),primary_key=True),
        sa.Column("task_id",sa.String(40),nullable=False),
        sa.Column("reviewer_id",sa.String(40),nullable=False),
        sa.Column("authority_ref",sa.String(500),nullable=False),
        sa.UniqueConstraint("outcome_id","task_id","reviewer_id","authority_ref",name="uq_crg_review_binding"))
    sa.Table("commercial_review_grant_requests",m,
        sa.Column("id",sa.String(40),primary_key=True),
        sa.Column("action",sa.String(16),nullable=False),
        sa.Column("authority_ref",sa.String(500),nullable=False),
        sa.UniqueConstraint("id","action","authority_ref",name="uq_crg_issue_binding"))
    sa.Table("commercial_review_grant_receipts",m,
        sa.Column("request_id",sa.String(40),primary_key=True),
        sa.Column("task_id",sa.String(40),nullable=False),
        sa.Column("reviewer_id",sa.String(40),nullable=False),
        sa.Column("after_version",sa.BigInteger,nullable=False),
        sa.Column("after_digest",sa.String(64),nullable=False),
        sa.UniqueConstraint("request_id","task_id","reviewer_id","after_version","after_digest",name="uq_crg_version_binding"))
    sa.Table(TABLE,m,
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
    return m
