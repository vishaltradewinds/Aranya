"""Current commercial identity boundary, shared by all economy APIs.

A token is an identity claim, not proof of current membership or resource rights.
Object-level grants and transaction-bound authorization remain separate controls.
"""
import time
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
    epoch=principal.identity_epoch
    expires=principal.session_expires
    epoch_profile=epoch is not None or expires is not None
    if epoch_profile and (type(epoch) is not int or not 0<=epoch<=2147483647
                         or type(expires) is not int or expires<=int(time.time())):
        raise HTTPException(403,"Current commercial session required")
    sql = _IDENTITY
    if epoch_profile:
        sql += " AND EXISTS (SELECT 1 FROM commercial_identity_epochs e WHERE e.user_id=u.id AND e.epoch=:epoch)"
    if lock and connection.dialect.name == "postgresql":
        sql += " FOR SHARE OF u, o"
    try:
        row = connection.execute(text(sql), {
            "user": principal.user_id, "org": principal.organization_id,
            "role": principal.role.value, "epoch":epoch,
        }).first()
        if row is not None and epoch_profile and lock and connection.dialect.name=="postgresql":
            row=connection.execute(text("SELECT 1 FROM commercial_identity_epochs WHERE user_id=:user AND epoch=:epoch FOR SHARE"),
                {"user":principal.user_id,"epoch":epoch}).first()
        if epoch_profile and expires<=int(time.time()):
            raise HTTPException(403,"Current commercial session required")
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
