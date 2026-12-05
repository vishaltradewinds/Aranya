"""Current commercial identity boundary, shared by all economy APIs.

A token is an identity claim, not proof of current membership or resource rights.
Object-level grants and transaction-bound authorization remain separate controls.
"""
from fastapi import Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .auth import Principal, current_principal, allowed

_IDENTITY = """
SELECT 1 FROM users u JOIN organizations o ON o.id=u.organization_id
WHERE u.id=:user AND u.organization_id=:org AND u.role=:role
  AND u.active=true AND o.org_type <> 'FOREST_DEPARTMENT'
"""

def assert_current_commercial_identity(connection, principal: Principal, *, lock=False):
    if principal.role.value.startswith("FOREST_"):
        raise HTTPException(403, "Application domain access denied")
    sql = _IDENTITY
    if lock and connection.dialect.name == "postgresql":
        sql += " FOR SHARE OF u, o"
    try:
        row = connection.execute(text(sql), {
            "user": principal.user_id, "org": principal.organization_id,
            "role": principal.role.value,
        }).first()
    except SQLAlchemyError:
        raise HTTPException(503, "Identity validation unavailable") from None
    if row is None:
        raise HTTPException(403, "Current commercial identity required")


def active_commercial_principal(principal: Principal = Depends(current_principal)) -> Principal:
    from .db import engine
    try:
        with engine.connect() as connection:
            assert_current_commercial_identity(connection, principal)
    except SQLAlchemyError:
        raise HTTPException(503, "Identity validation unavailable") from None
    return principal


def require_active_permission(permission: str):
    def dependency(principal: Principal = Depends(active_commercial_principal)) -> Principal:
        if not allowed(principal, permission):
            raise HTTPException(403, "Permission denied")
        return principal
    return Depends(dependency)
