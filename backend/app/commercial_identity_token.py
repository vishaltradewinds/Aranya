"""Verification-only commercial identity token profile for synthetic qualification.

Reuses the departmental public-key trust snapshot format, not its audience or
issuer. No signing key, token issuance endpoint, credential or account creation.
"""
import jwt
from .department_token import VerificationKeys, KEY_ID, NEXT_KEY_ID, MAX_LIFETIME, verification_keys
from .auth import Role, FOREST_ROLES

ISSUER = "aranya-identity-lab"
AUDIENCE = "aranya-identity-lab-api"
CLAIMS = frozenset(("sub","org","role","epoch","iat","exp","iss","aud"))


def verify(token, keys):
    if not isinstance(keys, VerificationKeys):
        raise ValueError("Explicit public trust snapshot required")
    if not isinstance(token, str) or not 1 <= len(token) <= 8192:
        raise ValueError("Invalid token size")
    header = jwt.get_unverified_header(token)
    kid = header.get("kid")
    if kid not in (KEY_ID, NEXT_KEY_ID) or header != {"alg":"EdDSA","kid":kid,"typ":"JWT"}:
        raise ValueError("Unexpected token header")
    key = keys.keys.get(kid)
    if key is None:
        raise ValueError("Untrusted verification key")
    claims = jwt.decode(token, key, algorithms=["EdDSA"], issuer=ISSUER,
                        audience=AUDIENCE,
                        options={"require":list(CLAIMS),"strict_aud":True})
    if set(claims) != CLAIMS:
        raise ValueError("Unexpected identity claims")
    for k in ("sub","org","role"):
        v = claims[k]
        if not isinstance(v,str) or not 0<len(v)<=256 or v.strip()!=v:
            raise ValueError("Invalid identity claim")
    if Role(claims["role"]) in FOREST_ROLES:
        raise ValueError("Commercial domain required")
    if (type(claims["iat"]) is not int or type(claims["exp"]) is not int
            or not 0<claims["exp"]-claims["iat"]<=MAX_LIFETIME):
        raise ValueError("Invalid token lifetime")
    if type(claims["epoch"]) is not int or not 0<=claims["epoch"]<=2147483647:
        raise ValueError("Invalid identity epoch")
    return claims
