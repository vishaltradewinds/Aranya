"""Read-only canonical account resolution for managed forest and commercial identities.

A signed epoch is accepted only when it matches the current canonical identity
history and an active, unrevoked enrollment/reactivation proof. This is a
pre-request snapshot; callers still need transaction-bound authorization for
writes. No grants, credential exchange, migration, or production authority.
"""
import time
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from .auth import Role, FOREST_ROLES
from .managed_identity_token import CurrentIdentity

_CURRENT_COMMERCIAL = text("""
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

_CURRENT_FOREST = text("""
SELECT u.id,u.organization_id,u.role,e.epoch
FROM users u
JOIN organizations o ON o.id=u.organization_id
JOIN forest_identity_epochs e ON e.user_id=u.id
JOIN forest_identity_bindings b
  ON b.user_id=e.user_id AND b.binding_sha256=e.binding_sha256
JOIN forest_identity_receipts x
  ON x.request_id=e.last_request_id AND x.target_id=e.user_id
 AND x.after_epoch=e.epoch
JOIN forest_identity_requests r
  ON r.id=x.request_id AND r.target_id=x.target_id
 AND r.organization_id=u.organization_id
 AND r.action=x.action AND r.request_digest=x.request_digest
 AND r.binding_sha256=e.binding_sha256 AND r.target_role=u.role
JOIN forest_identity_proofs p
  ON p.request_id=r.id AND p.user_id=u.id
 AND p.binding_sha256=e.binding_sha256 AND p.action=r.action
WHERE u.id=:user AND u.organization_id=:org AND u.active=true
  AND u.role IN ('FOREST_HEADQUARTERS','FOREST_SUPERVISOR','FOREST_FIELD',
                 'FOREST_CONTROL_ROOM','FOREST_IT','FOREST_SCIENCE')
  AND o.org_type='FOREST_DEPARTMENT'
  AND x.action IN ('ENROLL','REACTIVATE')
  AND p.revoked=false AND p.verified_at<=:now AND p.valid_until>:now
  AND e.epoch BETWEEN 0 AND 2147483647
""")

def resolve_current(connection,user_id,organization_id,domain,*,lock=False):
    """Resolve one exact current account; missing or inconsistent records deny."""
    if domain not in ("economy","forest"):
        return None
    if any(not isinstance(v,str) or not 1<=len(v)<=40 or v.strip()!=v
           for v in (user_id,organization_id)):
        return None
    statement = _CURRENT_FOREST if domain == "forest" else _CURRENT_COMMERCIAL
    params={"user":user_id,"org":organization_id}
    if domain == "forest":
        params["now"]=int(time.time())
    if lock and connection.dialect.name == "postgresql" and domain == "forest":
        statement = statement.columns().execution_options() if False else statement
        statement = text(str(statement) + " FOR SHARE OF u,o,e,b,x,r,p")
    elif lock and connection.dialect.name != "sqlite":
        raise RuntimeError("Managed identity lock unavailable")
    try:
        row=connection.execute(statement,params).mappings().one_or_none()
    except SQLAlchemyError:
        raise RuntimeError("Managed identity resolution unavailable") from None
    if row is None:
        return None
    try:
        role=Role(row["role"])
    except (ValueError,TypeError):
        return None
    if (type(row["epoch"]) is not int
            or (domain == "forest" and role not in FOREST_ROLES)
            or (domain == "economy" and role in FOREST_ROLES)):
        return None
    return CurrentIdentity(row["id"],row["organization_id"],role,domain,row["epoch"],True)

def make_resolver(connection):
    """Bind a request-local connection; never cache an account snapshot."""
    return lambda user,org,domain:resolve_current(connection,user,org,domain)
