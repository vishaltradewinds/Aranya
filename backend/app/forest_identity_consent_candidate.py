"""Rollback-only provenance schema candidate; not a registered migration.

Records verifier-observed session and request confirmation metadata, not
a digital signature over the request or proof of real institutional consent.
Never stores bearer tokens or private keys.
"""
from hashlib import sha256
import jwt
import sqlalchemy as sa
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from .forest_identity_session_lab import guard
from .db_security_probe import identity
from .forest_identity_lifecycle import require

TABLE="public.forest_identity_consent_candidate"
DDL="""
CREATE TABLE public.forest_identity_consent_candidate (
  request_id varchar(40) NOT NULL,
  stage varchar(8) NOT NULL CHECK (stage IN ('REQUEST','APPROVE')),
  organization_id varchar(40) NOT NULL,
  target_id varchar(40) NOT NULL,
  action varchar(16) NOT NULL,
  target_role varchar(50) NOT NULL,
  request_digest varchar(64) NOT NULL,
  actor_id varchar(40) NOT NULL,
  authority_id varchar(40) NOT NULL,
  actor_epoch bigint NOT NULL CHECK(actor_epoch BETWEEN 0 AND 2147483647),
  actor_receipt_id varchar(40) NOT NULL REFERENCES public.forest_identity_proofs(request_id),
  approval_request_id varchar(40),
  recorded_at bigint NOT NULL CHECK(recorded_at>=0),
  session_expires bigint NOT NULL CHECK(session_expires>recorded_at AND session_expires-recorded_at<=300),
  issuer varchar(512) NOT NULL,
  key_id varchar(64) NOT NULL,
  key_sha256 varchar(64) NOT NULL CHECK(key_sha256 ~ '^[0-9a-f]{64}$'),
  session_sha256 varchar(64) NOT NULL CHECK(session_sha256 ~ '^[0-9a-f]{64}$'),
  delegation_sha256 varchar(64) NOT NULL CHECK(delegation_sha256 ~ '^[0-9a-f]{64}$'),
  proof_sha256 varchar(64) NOT NULL CHECK(proof_sha256 ~ '^[0-9a-f]{64}$'),
  PRIMARY KEY(request_id,stage),
  CHECK(actor_id<>target_id),
  CHECK((stage='REQUEST' AND approval_request_id IS NULL) OR
        (stage='APPROVE' AND approval_request_id IS NOT NULL AND approval_request_id=request_id)),
  FOREIGN KEY(request_id,target_id,action,request_digest)
    REFERENCES public.forest_identity_requests(id,target_id,action,request_digest),
  FOREIGN KEY(approval_request_id,request_digest)
    REFERENCES public.forest_identity_approvals(request_id,request_digest),
  FOREIGN KEY(actor_receipt_id,actor_id,actor_epoch)
    REFERENCES public.forest_identity_receipts(request_id,target_id,after_epoch),
  FOREIGN KEY(authority_id,actor_id,organization_id,action,target_role,stage)
    REFERENCES public.forest_identity_authorities(id,actor_id,organization_id,action,target_role,function)
)
"""
VALIDATE="""
CREATE FUNCTION public.aranya_validate_fi_consent_candidate() RETURNS trigger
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
  THEN RAISE EXCEPTION 'Invalid fixture consent linkage' USING ERRCODE='23514'; END IF;
  RETURN NEW;
END; $fi_consent$
"""

def install(c):
    guard(c);identity(c)
    require(c.execute(sa.text("SELECT to_regclass(:name) IS NULL"),{"name":TABLE}).scalar_one())
    c.exec_driver_sql(DDL)
    c.exec_driver_sql(VALIDATE)
    c.exec_driver_sql("REVOKE ALL ON "+TABLE+" FROM PUBLIC")
    c.exec_driver_sql("REVOKE ALL ON FUNCTION public.aranya_validate_fi_consent_candidate() FROM PUBLIC")
    c.exec_driver_sql("CREATE TRIGGER fi_validate_consent BEFORE INSERT ON "+TABLE+
                      " FOR EACH ROW EXECUTE FUNCTION public.aranya_validate_fi_consent_candidate()")
    c.exec_driver_sql("CREATE TRIGGER aranya_protect_row BEFORE UPDATE OR DELETE ON "+TABLE+
                      " FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_forest_identity_record()")
    c.exec_driver_sql("CREATE TRIGGER aranya_protect_truncate BEFORE TRUNCATE ON "+TABLE+
                      " FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_forest_identity_record()")

def record(c,r,stage,session,token,trust,authority_id,at):
    guard(c);identity(c)
    # Invoked only immediately after successful cryptographic session verification
    # and canonical row locks, within the recording operation's savepoint.
    row=c.execute(sa.text("""SELECT e.last_request_id,p.provider_evidence_sha256,d.delegation_evidence_sha256
       FROM public.forest_identity_epochs e JOIN public.forest_identity_proofs p ON p.request_id=e.last_request_id
       JOIN public.forest_identity_authorities d ON d.id=:authority
       WHERE e.user_id=:actor AND e.epoch=:epoch"""),
       dict(authority=authority_id,actor=session.user_id,epoch=session.identity_epoch)).mappings().one()
    kid=jwt.get_unverified_header(token)["kid"]
    public=trust.keys[kid].public_bytes(Encoding.Raw,PublicFormat.Raw)
    values=dict(request_id=r.request_id,stage=stage,organization_id=r.organization_id,target_id=r.target_id,
        action=r.action.value,target_role=r.target_role.value,request_digest=r.digest(),actor_id=session.user_id,
        authority_id=authority_id,actor_epoch=session.identity_epoch,actor_receipt_id=row["last_request_id"],
        approval_request_id=r.request_id if stage=="APPROVE" else None,recorded_at=at,session_expires=session.session_expires,
        issuer=trust.issuer,key_id=kid,key_sha256=sha256(public).hexdigest(),session_sha256=sha256(token.encode("ascii")).hexdigest(),
        delegation_sha256=row["delegation_evidence_sha256"],proof_sha256=row["provider_evidence_sha256"])
    cols=",".join(values)
    binds=",".join(":"+k for k in values)
    require(c.execute(sa.text(f"INSERT INTO {TABLE} ({cols}) VALUES ({binds}) RETURNING request_id"),values).scalar_one()==r.request_id)
    return dict(stage=stage,actor_epoch=session.identity_epoch,actor_receipt_id=row["last_request_id"],
                authenticated_recording_observed=True,request_signature_verified=False,production_authorized=False)
