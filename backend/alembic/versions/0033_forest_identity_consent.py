"""Additive canonical identity authorization provenance. No backfill."""
import sqlalchemy as sa
from alembic import op

revision="0033_forest_identity_consent"
down_revision="0032_forest_identity"
branch_labels=None
depends_on=None

def consent_metadata(m):
    return sa.Table("forest_identity_consents",m,
        sa.Column("request_id",sa.String(40),nullable=False,primary_key=True),
        sa.Column("stage",sa.String(8),nullable=False,primary_key=True),
        sa.Column("organization_id",sa.String(40),nullable=False),
        sa.Column("target_id",sa.String(40),nullable=False),
        sa.Column("action",sa.String(16),nullable=False),
        sa.Column("target_role",sa.String(50),nullable=False),
        sa.Column("request_digest",sa.String(64),nullable=False),
        sa.Column("actor_id",sa.String(40),nullable=False),
        sa.Column("authority_id",sa.String(40),nullable=False),
        sa.Column("actor_epoch",sa.BigInteger(),nullable=False),
        sa.Column("actor_receipt_id",sa.String(40),nullable=False),
        sa.Column("approval_request_id",sa.String(40),nullable=True),
        sa.Column("recorded_at",sa.BigInteger(),nullable=False),
        sa.Column("session_expires",sa.BigInteger(),nullable=False),
        sa.Column("issuer",sa.String(512),nullable=False),
        sa.Column("key_id",sa.String(64),nullable=False),
        sa.Column("key_sha256",sa.String(64),nullable=False),
        sa.Column("session_sha256",sa.String(64),nullable=False),
        sa.Column("delegation_sha256",sa.String(64),nullable=False),
        sa.Column("proof_sha256",sa.String(64),nullable=False),
        sa.CheckConstraint("stage IN ('REQUEST','APPROVE')"),
        sa.CheckConstraint("actor_epoch BETWEEN 0 AND 2147483647"),
        sa.CheckConstraint("recorded_at>=0"),
        sa.CheckConstraint("session_expires>recorded_at AND session_expires-recorded_at<=300"),
        sa.CheckConstraint("actor_id<>target_id"),
        sa.CheckConstraint("(stage='REQUEST' AND approval_request_id IS NULL) OR (stage='APPROVE' AND approval_request_id IS NOT NULL AND approval_request_id=request_id)"),
        sa.CheckConstraint("length(request_digest)=64 AND length(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(request_digest,'0',''),'1',''),'2',''),'3',''),'4',''),'5',''),'6',''),'7',''),'8',''),'9',''),'a',''),'b',''),'c',''),'d',''),'e',''),'f',''))=0"),
        sa.CheckConstraint("length(key_sha256)=64 AND length(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(key_sha256,'0',''),'1',''),'2',''),'3',''),'4',''),'5',''),'6',''),'7',''),'8',''),'9',''),'a',''),'b',''),'c',''),'d',''),'e',''),'f',''))=0"),
        sa.CheckConstraint("length(session_sha256)=64 AND length(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(session_sha256,'0',''),'1',''),'2',''),'3',''),'4',''),'5',''),'6',''),'7',''),'8',''),'9',''),'a',''),'b',''),'c',''),'d',''),'e',''),'f',''))=0"),
        sa.CheckConstraint("length(delegation_sha256)=64 AND length(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(delegation_sha256,'0',''),'1',''),'2',''),'3',''),'4',''),'5',''),'6',''),'7',''),'8',''),'9',''),'a',''),'b',''),'c',''),'d',''),'e',''),'f',''))=0"),
        sa.CheckConstraint("length(proof_sha256)=64 AND length(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(proof_sha256,'0',''),'1',''),'2',''),'3',''),'4',''),'5',''),'6',''),'7',''),'8',''),'9',''),'a',''),'b',''),'c',''),'d',''),'e',''),'f',''))=0"),
        sa.ForeignKeyConstraint(["actor_receipt_id"],["forest_identity_proofs.request_id"]),
        sa.ForeignKeyConstraint(["request_id","target_id","action","request_digest"],["forest_identity_requests.id","forest_identity_requests.target_id","forest_identity_requests.action","forest_identity_requests.request_digest"]),
        sa.ForeignKeyConstraint(["approval_request_id","request_digest"],["forest_identity_approvals.request_id","forest_identity_approvals.request_digest"]),
        sa.ForeignKeyConstraint(["actor_receipt_id","actor_id","actor_epoch"],["forest_identity_receipts.request_id","forest_identity_receipts.target_id","forest_identity_receipts.after_epoch"]),
        sa.ForeignKeyConstraint(["authority_id","actor_id","organization_id","action","target_role","stage"],["forest_identity_authorities.id","forest_identity_authorities.actor_id","forest_identity_authorities.organization_id","forest_identity_authorities.action","forest_identity_authorities.target_role","forest_identity_authorities.function"]),
    )

VALIDATE="""
CREATE FUNCTION public.aranya_validate_fi_consent() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog AS $fi_consent$
BEGIN
  IF NOT EXISTS (
      SELECT 1 FROM public.forest_identity_requests r
      WHERE r.id=NEW.request_id AND r.organization_id=NEW.organization_id
        AND r.target_role=NEW.target_role
        AND ((NEW.stage='REQUEST' AND r.initiator_id=NEW.actor_id
              AND r.initiator_authority_id=NEW.authority_id)
          OR (NEW.stage='APPROVE' AND EXISTS (
             SELECT 1 FROM public.forest_identity_approvals a
             WHERE a.request_id=r.id AND a.approver_id=NEW.actor_id AND a.authority_id=NEW.authority_id
               AND a.approved_at=NEW.recorded_at))))
     OR NOT EXISTS (
      SELECT 1 FROM public.forest_identity_epochs e
      JOIN public.users u ON u.id=e.user_id
      JOIN public.forest_identity_proofs p ON p.request_id=e.last_request_id
      JOIN public.forest_identity_authorities d ON d.id=NEW.authority_id
      WHERE e.user_id=NEW.actor_id AND e.epoch=NEW.actor_epoch AND e.last_request_id=NEW.actor_receipt_id
        AND u.active AND u.role='FOREST_HEADQUARTERS' AND u.organization_id=NEW.organization_id
        AND p.user_id=u.id AND p.binding_sha256=e.binding_sha256 AND NOT p.revoked
        AND p.verified_at<=NEW.recorded_at AND NEW.recorded_at<p.valid_until
        AND p.provider_evidence_sha256=NEW.proof_sha256
        AND d.active AND d.valid_from<=NEW.recorded_at AND NEW.recorded_at<d.valid_until
        AND d.delegation_evidence_sha256=NEW.delegation_sha256)
  THEN RAISE EXCEPTION 'Invalid consent linkage' USING ERRCODE='23514'; END IF;
  RETURN NEW;
END; $fi_consent$
"""
SQLITE_VALIDATE="""CREATE TRIGGER fi_validate_consent BEFORE INSERT ON forest_identity_consents
FOR EACH ROW BEGIN
  SELECT RAISE(ABORT,'Invalid consent linkage') WHERE NOT EXISTS (
      SELECT 1 FROM forest_identity_requests r
      WHERE r.id=NEW.request_id AND r.organization_id=NEW.organization_id
        AND r.target_role=NEW.target_role
        AND ((NEW.stage='REQUEST' AND r.initiator_id=NEW.actor_id
              AND r.initiator_authority_id=NEW.authority_id)
          OR (NEW.stage='APPROVE' AND EXISTS (
             SELECT 1 FROM forest_identity_approvals a
             WHERE a.request_id=r.id AND a.approver_id=NEW.actor_id AND a.authority_id=NEW.authority_id
               AND a.approved_at=NEW.recorded_at))))
     OR NOT EXISTS (
      SELECT 1 FROM forest_identity_epochs e
      JOIN users u ON u.id=e.user_id
      JOIN forest_identity_proofs p ON p.request_id=e.last_request_id
      JOIN forest_identity_authorities d ON d.id=NEW.authority_id
      WHERE e.user_id=NEW.actor_id AND e.epoch=NEW.actor_epoch AND e.last_request_id=NEW.actor_receipt_id
        AND u.active AND u.role='FOREST_HEADQUARTERS' AND u.organization_id=NEW.organization_id
        AND p.user_id=u.id AND p.binding_sha256=e.binding_sha256 AND NOT p.revoked
        AND p.verified_at<=NEW.recorded_at AND NEW.recorded_at<p.valid_until
        AND p.provider_evidence_sha256=NEW.proof_sha256
        AND d.active AND d.valid_from<=NEW.recorded_at AND NEW.recorded_at<d.valid_until
        AND d.delegation_evidence_sha256=NEW.delegation_sha256);
END"""

def upgrade():
    bind=op.get_bind()
    if bind.dialect.name not in ("postgresql","sqlite"):
        raise RuntimeError("Unsupported consent schema dialect")
    m=sa.MetaData()
    for name,keys in (
        ("proofs",("request_id",)),("requests",("id","target_id","action","request_digest")),
        ("approvals",("request_id","request_digest")),("receipts",("request_id","target_id","after_epoch")),
        ("authorities",("id","actor_id","organization_id","action","target_role","function"))):
        sa.Table("forest_identity_"+name,m,*(sa.Column(k,sa.BigInteger if k=="after_epoch" else sa.String(64)) for k in keys))
    consent_metadata(m).create(bind,checkfirst=False)
    if bind.dialect.name=="postgresql":
        op.execute(VALIDATE)
        op.execute("REVOKE ALL ON public.forest_identity_consents FROM PUBLIC")
        op.execute("REVOKE ALL ON FUNCTION public.aranya_validate_fi_consent() FROM PUBLIC")
        op.execute("CREATE TRIGGER fi_validate_consent BEFORE INSERT ON public.forest_identity_consents FOR EACH ROW EXECUTE FUNCTION public.aranya_validate_fi_consent()")
        op.execute("CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON public.forest_identity_consents FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_forest_identity_record()")
        op.execute("CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON public.forest_identity_consents FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_forest_identity_record()")
    else:
        op.execute(SQLITE_VALIDATE)
        for action in ("UPDATE","DELETE"):
            op.execute(f"CREATE TRIGGER aranya_forest_identity_consents_{action.lower()} BEFORE {action} ON forest_identity_consents BEGIN SELECT RAISE(ABORT,'Protected forest identity record'); END")

def downgrade():
    raise RuntimeError("Destructive rollback is disabled; use approved recovery.")
