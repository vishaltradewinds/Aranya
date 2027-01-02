"""Shared transaction-local Forest identity and action-context authorization.

The caller owns the transaction and must hold it through the protected read/write.
This is application authorization only; it does not establish statutory authority.
"""
import os
import time
from fastapi import HTTPException
from sqlalchemy import text

from .auth import Principal
from .forest_rbac import role_permits
from .managed_identity_resolution import resolve_current

# Fixed identifiers only. Never accept a table name from request data.
_ACTION_GRANTS = {
    "observation:submit": ("forest_observation_grants", "a"),
    "wildfire:review": ("forest_review_grants", "a"),
    "wildfire:incident-open-test": ("forest_incident_grants", "a"),
    "wildfire:response-assign-test": ("forest_response_grants", "a"),
    "wildfire:incident-close-test": ("forest_closure_grants", "a"),
    "wildfire:recovery-assess-test": ("forest_recovery_grants", "a"),
}


def lock_forest_identity(connection, principal: Principal) -> bool:
    """Revalidate managed identity epoch and session expiry in caller transaction.

    Managed requests must carry the signed identity epoch and expiry. The
    canonical account, current enrollment proof and identity epoch are read
    and row-locked on the same connection as the protected action. Synthetic
    legacy principals are accepted only in the isolated test simulation profile.
    """
    if principal.identity_epoch is None or principal.session_expires is None:
        return (os.environ.get("ARANYA_ENV") == "test"
                and os.environ.get("ARANYA_SIMULATION") == "true")
    if type(principal.identity_epoch) is not int or type(principal.session_expires) is not int:
        return False
    if principal.session_expires <= int(time.time()):
        return False
    try:
        current = resolve_current(
            connection, principal.user_id, principal.organization_id,
            "forest", lock=True,
        )
    except Exception:
        raise HTTPException(status_code=503, detail="Forest identity verification unavailable") from None
    return bool(
        current is not None and current.active is True
        and current.user_id == principal.user_id
        and current.organization_id == principal.organization_id
        and current.role == principal.role
        and current.epoch == principal.identity_epoch
        and current.domain == "forest"
    )


def lock_forest_action_context(connection, principal: Principal, unit_id: str, action: str) -> bool:
    """Lock and verify current user, organization, unit, context and action grant.

    Must be called inside the same caller-owned transaction as the protected
    operation. PostgreSQL locks the authorization rows until that transaction
    ends. SQLite callers must begin their explicit lab write transaction first.
    """
    if not lock_forest_identity(connection, principal):
        return False
    if not role_permits(principal.role, action):
        return False
    grant = _ACTION_GRANTS.get(action)
    if grant is None:
        return False
    if connection.dialect.name == "postgresql":
        lock = " FOR SHARE OF a,g,f,o,u"
    elif connection.dialect.name == "sqlite":
        lock = ""
    else:
        raise HTTPException(status_code=503, detail="Unsupported database")
    table, alias = grant
    statement = text(f"""
        SELECT 1
        FROM {table} {alias}
        JOIN forest_context_grants g
          ON g.organization_id={alias}.organization_id
         AND g.unit_id={alias}.unit_id AND g.user_id={alias}.user_id
        JOIN forest_units f
          ON f.organization_id={alias}.organization_id AND f.id={alias}.unit_id
        JOIN organizations o ON o.id={alias}.organization_id
        JOIN users u ON u.id={alias}.user_id
                    AND u.organization_id={alias}.organization_id
        WHERE {alias}.organization_id=:org AND {alias}.unit_id=:unit
          AND {alias}.user_id=:actor AND u.role=:role
          AND o.org_type='FOREST_DEPARTMENT'
          AND {alias}.active=true AND g.active=true
          AND f.active=true AND u.active=true
        {lock}
    """)
    return connection.execute(statement, {
        "org": principal.organization_id,
        "unit": unit_id,
        "actor": principal.user_id,
        "role": principal.role.value,
    }).first() is not None
