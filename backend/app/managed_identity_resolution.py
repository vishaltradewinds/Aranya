"""Read-only canonical commercial account resolution for the unmounted managed verifier.

Never synthesize epochs or reuse commercial epoch records for forest accounts.
No grants, credential exchange, migration, route, or production authority.
"""
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from .auth import Role, FOREST_ROLES
from .managed_identity_token import CurrentIdentity

_CURRENT=text("""
SELECT u.id,u.organization_id,u.role,e.epoch
FROM users u
JOIN organizations o ON o.id=u.organization_id
JOIN commercial_identity_epochs e ON e.user_id=u.id
JOIN commercial_identity_bindings b ON b.user_id=u.id
JOIN commercial_identity_requests r ON r.id=b.request_id
JOIN commercial_identity_execution_receipts x ON x.request_id=r.id
JOIN commercial_identity_enrollment_proofs p ON p.request_id=r.id
WHERE u.id=:user AND u.organization_id=:org AND u.active=true
  AND o.org_type='COMMERCIAL'
  AND r.action='INVITE' AND r.target_id=u.id
  AND r.organization_id=u.organization_id AND r.identity_binding=b.binding
  AND r.target_role=u.role
  AND x.target_id=u.id AND x.request_digest=r.request_digest
  AND x.before_epoch IS NULL AND x.after_epoch=0
  AND p.binding=b.binding AND p.revoked=false
  AND p.verified_at<=CURRENT_TIMESTAMP AND p.valid_until>CURRENT_TIMESTAMP
  AND e.epoch BETWEEN 0 AND 2147483647
""")

def resolve_current(connection,user_id,organization_id,domain):
    """Pre-request snapshot only; no transaction-lock or role-grant claim."""
    if domain!="economy":
        return None
    if any(not isinstance(v,str) or not 1<=len(v)<=40 or v.strip()!=v
           for v in (user_id,organization_id)):
        return None
    try:
        row=connection.execute(_CURRENT,{"user":user_id,"org":organization_id}).mappings().one_or_none()
    except SQLAlchemyError:
        raise ValueError("Managed account resolution unavailable") from None
    if row is None:
        return None
    try:
        role=Role(row["role"])
    except (ValueError,TypeError):
        return None
    if role in FOREST_ROLES or type(row["epoch"]) is not int:
        return None
    return CurrentIdentity(row["id"],row["organization_id"],role,"economy",row["epoch"],True)

def make_resolver(connection):
    return lambda user,org,domain:resolve_current(connection,user,org,domain)
