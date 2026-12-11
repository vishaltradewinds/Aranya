"""Canonical provenance recording helper; migration 0033 owns DDL.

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

TABLE="public.forest_identity_consents"

def install(c):
    """Verify migrated schema, never recreate it in the runtime."""
    guard(c);identity(c)
    require(c.execute(sa.text("SELECT version_num FROM public.alembic_version")).scalar_one()=="0033_forest_identity_consent")
    require(c.execute(sa.text("SELECT count(*) FROM "+TABLE)).scalar_one()==0)
    require(c.execute(sa.text("""SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgenabled='O'
        AND tgrelid='public.forest_identity_consents'::regclass
        AND tgname IN ('fi_validate_consent','aranya_protect_row','aranya_protect_truncate')""")).scalar_one()==3)

def consent_values(c,r,stage,session,token,trust,authority_id,at):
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
    return values

def record(c,r,stage,session,token,trust,authority_id,at,record_row):
    from .forest_identity_restricted_record_lab import persist
    values=consent_values(c,r,stage,session,token,trust,authority_id,at)
    require(persist(c,stage,record_row,values)==r.request_id)
    return dict(stage=stage,actor_epoch=values["actor_epoch"],actor_receipt_id=values["actor_receipt_id"],
                authenticated_recording_observed=True,request_signature_verified=False,production_authorized=False)
