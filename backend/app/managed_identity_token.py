"""Unmounted managed identity verification contract; no issuer or release authority.

Only explicit, immutable public trust snapshots are accepted. The caller must
supply a trusted current-account resolver; a signed epoch is not proof that
the account remains current. No legacy token fallback or network key lookup.
"""
from dataclasses import dataclass
from types import MappingProxyType
from urllib.parse import urlsplit
import re
import time
import jwt
from .department_token import public_key, MAX_LIFETIME
from .auth import Principal, Role, FOREST_ROLES

AUDIENCES={"forest":"aranya-managed-forest-api","economy":"aranya-managed-economy-api"}
CLAIMS=frozenset(("sub","org","role","domain","epoch","iat","exp","iss","aud"))
KID=re.compile(r"[A-Za-z0-9_-]{1,64}")

@dataclass(frozen=True)
class CurrentIdentity:
    user_id: str
    organization_id: str
    role: Role
    domain: str
    epoch: int
    active: bool

@dataclass(frozen=True)
class ManagedTrust:
    issuer: str
    domain: str
    keys: object

def trust_snapshot(issuer,domain,keys):
    if domain not in AUDIENCES or not isinstance(issuer,str) or not 1<=len(issuer)<=512:
        raise ValueError("Invalid managed identity trust")
    try:
        u=urlsplit(issuer)
        if (u.scheme!="https" or not u.hostname or u.username or u.password
                or u.query or u.fragment or issuer.strip()!=issuer
                or any(c in issuer for c in ("?","#","\\"))
                or any(c.isspace() for c in issuer)
                or u.hostname in ("localhost","127.0.0.1","::1")
                or u.hostname.endswith(".localhost") or u.hostname.endswith(".")):
            raise ValueError("Invalid issuer")
        _=u.port
    except ValueError:
        raise ValueError("Invalid managed issuer") from None
    if (not isinstance(keys,dict) or not 1<=len(keys)<=2
            or any(not isinstance(k,str) or not KID.fullmatch(k) for k in keys)
            or any(not isinstance(v,str) for v in keys.values())
            or len(set(keys.values()))!=len(keys)):
        raise ValueError("Invalid managed public trust snapshot")
    try:
        return ManagedTrust(issuer,domain,MappingProxyType({k:public_key(v) for k,v in keys.items()}))
    except (RuntimeError,ValueError,TypeError):
        raise ValueError("Invalid managed public key") from None

def verify_session(token,trust,resolve_current):
    """Resolve exact signed identity against current authoritative membership.

    Resolver must use trusted storage and reject ambiguous or absent records.
    This pre-request check does not replace transaction-bound authorization.
    """
    if not isinstance(trust,ManagedTrust) or trust.domain not in AUDIENCES or not callable(resolve_current):
        raise ValueError("Explicit managed trust and account resolver required")
    if not isinstance(token,str) or not 1<=len(token)<=8192:
        raise ValueError("Invalid managed token size")
    header=jwt.get_unverified_header(token)
    kid=header.get("kid")
    if not isinstance(kid,str) or not KID.fullmatch(kid) or header!={"alg":"EdDSA","kid":kid,"typ":"JWT"}:
        raise ValueError("Unexpected managed token header")
    key=trust.keys.get(kid)
    if key is None:
        raise ValueError("Untrusted managed verification key")
    claims=jwt.decode(token,key,algorithms=["EdDSA"],issuer=trust.issuer,
        audience=AUDIENCES[trust.domain],options={"require":list(CLAIMS),"strict_aud":True})
    if set(claims)!=CLAIMS or claims["domain"]!=trust.domain:
        raise ValueError("Unexpected managed identity claims")
    for k in ("sub","org","role"):
        v=claims[k]
        if not isinstance(v,str) or not 1<=len(v)<=256 or v.strip()!=v:
            raise ValueError("Invalid managed identity claim")
    role=Role(claims["role"])
    if (role in FOREST_ROLES)!=(trust.domain=="forest"):
        raise ValueError("Managed domain role mismatch")
    epoch=claims["epoch"]
    if type(epoch) is not int or not 0<=epoch<=2147483647:
        raise ValueError("Invalid managed identity epoch")
    iat,exp=claims["iat"],claims["exp"]
    if type(iat) is not int or type(exp) is not int or not 0<exp-iat<=MAX_LIFETIME:
        raise ValueError("Invalid managed session lifetime")
    account=resolve_current(claims["sub"],claims["org"],trust.domain)
    if (not isinstance(account,CurrentIdentity) or account.active is not True
            or type(account.epoch) is not int or not isinstance(account.role,Role)
            or (account.user_id,account.organization_id,account.role,account.domain,account.epoch)
               !=(claims["sub"],claims["org"],role,trust.domain,epoch)
            or exp<=int(time.time())):
        raise ValueError("Current managed identity required")
    return Principal(claims["sub"],claims["org"],role,epoch,exp)
