"""Explicit synthetic verification-only dependency for commercial APIs.

Not enabled in main.py; never falls back to legacy HS256 credentials.
A verified principal carries its epoch into existing transaction rechecks.
"""
import jwt
from fastapi import Depends,HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from .auth import Principal,Role,bearer
from .commercial_identity_token import verify

def make_epoch_principal(trust):
    def dependency(credentials:HTTPAuthorizationCredentials=Depends(bearer))->Principal:
        if credentials is None:
            raise HTTPException(401,"Authentication required")
        try:
            claims=verify(credentials.credentials,trust)
            return Principal(claims["sub"],claims["org"],Role(claims["role"]),
                             claims["epoch"],claims["exp"])
        except (ValueError,TypeError,KeyError,OverflowError,jwt.InvalidTokenError):
            raise HTTPException(401,"Invalid commercial session") from None
    return dependency
