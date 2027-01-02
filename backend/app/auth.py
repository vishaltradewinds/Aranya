import os
from datetime import datetime, timedelta, timezone
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from dataclasses import dataclass
from enum import Enum

class Role(str, Enum):
    PRODUCER="PRODUCER"
    FPO="FPO"
    AGGREGATOR="AGGREGATOR"
    PROCESSOR="PROCESSOR"
    BUYER="BUYER"
    TRANSPORTER="TRANSPORTER"
    WAREHOUSE="WAREHOUSE"
    GOVERNMENT="GOVERNMENT"
    COMPLIANCE="COMPLIANCE"
    RESEARCH="RESEARCH"
    ADMIN="ADMIN"
    FOREST_HEADQUARTERS="FOREST_HEADQUARTERS"
    FOREST_SUPERVISOR="FOREST_SUPERVISOR"
    FOREST_FIELD="FOREST_FIELD"
    FOREST_CONTROL_ROOM="FOREST_CONTROL_ROOM"
    FOREST_IT="FOREST_IT"
    FOREST_SCIENCE="FOREST_SCIENCE"

FOREST_ROLES=frozenset({
    Role.FOREST_HEADQUARTERS, Role.FOREST_SUPERVISOR, Role.FOREST_FIELD,
    Role.FOREST_CONTROL_ROOM, Role.FOREST_IT, Role.FOREST_SCIENCE,
})

ROLE_PERMISSIONS={
    Role.PRODUCER: {"lot:create","lot:read","audit:read:self","evidence:create","network:create","network:read","journey:create","journey:read","journey:advance"},
    Role.FPO: {"lot:create","lot:read","audit:read:org","lot:transition","evidence:create","network:create","network:read","network:link"},
    Role.AGGREGATOR: {"lot:read","movement:create","audit:read:org","lot:transition","network:create","network:read","network:link"},
    Role.PROCESSOR: {"lot:read","order:create","audit:read:org","lot:transition","network:create","network:read","network:link"},
    Role.BUYER: {"lot:read","order:create","audit:read:org","lot:transition","network:create","network:read","network:link"},
    Role.TRANSPORTER: {"movement:read","movement:update","audit:read:assigned","lot:transition","network:create","network:read"},
    Role.WAREHOUSE: {"lot:read","movement:update","audit:read:assigned","lot:transition","network:create","network:read"},
    Role.GOVERNMENT: {"lot:read:jurisdiction","audit:read:jurisdiction","network:read"},
    Role.COMPLIANCE: {"audit:read:jurisdiction","evidence:review","lot:transition","network:read"},
    Role.RESEARCH: {"read:anonymized","network:create","network:read","network:link"},
    Role.ADMIN: {"*"},
}

for _role in ROLE_PERMISSIONS:
    if _role != Role.ADMIN:
        ROLE_PERMISSIONS[_role].update({"journey:create","journey:read","journey:advance","work:create","work:read","work:update","work:outcome"})

for _role in ROLE_PERMISSIONS:
    if _role != Role.ADMIN:
        ROLE_PERMISSIONS[_role].update({"transaction:handover","transaction:accept","transaction:settlement"})

@dataclass(frozen=True)
class Principal:
    user_id:str
    organization_id:str
    role:Role
    identity_epoch:int|None=None
    session_expires:int|None=None

def allowed(principal:Principal, permission:str)->bool:
    if principal.role in FOREST_ROLES:
        return permission == "forest:context:read"
    if permission.startswith("forest:"):
        return False
    permissions=ROLE_PERMISSIONS.get(principal.role,set())
    return "*" in permissions or permission in permissions

JWT_ALGORITHM="HS256"
JWT_SECRET=os.getenv("ARANYA_JWT_SECRET")
_VERIFY_KEY=None
_VERIFY_AUDIENCE=None
_profiles=[name for name in ("READ","DOSSIER") if "ARANYA_SYNTHETIC_"+name+"_VERIFY_KEY" in os.environ]
if _profiles:
    if (len(_profiles)!=1 or JWT_SECRET is not None or os.environ.get("ARANYA_ENV")!="test"
        or os.environ.get("ARANYA_SIMULATION")!="true"):
        raise RuntimeError("Verification-only profile requires isolated synthetic runtime")
    _profile=_profiles[0]
    if (os.environ.get("ARANYA_REDUCED_"+_profile+"_FIXTURE")!="true"
        or os.environ.get("ARANYA_REDUCED_"+("READ" if _profile=="DOSSIER" else "DOSSIER")+"_FIXTURE") is not None):
        raise RuntimeError("Verification-only fixture mismatch")
    from .department_token import verification_keys,AUDIENCE,DOSSIER_AUDIENCE
    _VERIFY_AUDIENCE=AUDIENCE if _profile=="READ" else DOSSIER_AUDIENCE
    _VERIFY_KEY=verification_keys(os.environ["ARANYA_SYNTHETIC_"+_profile+"_VERIFY_KEY"])
elif any("ARANYA_REDUCED_"+name+"_FIXTURE" in os.environ for name in ("READ","DOSSIER")):
    raise RuntimeError("Restricted fixture requires its public verification key")
elif not JWT_SECRET:
    raise RuntimeError("ARANYA_JWT_SECRET must be configured")
bearer=HTTPBearer(auto_error=False)

def issue_token(principal:Principal, expires_minutes:int=60)->str:
    if _VERIFY_KEY is not None:
        raise RuntimeError("Verification-only runtime cannot issue tokens")
    now=datetime.now(timezone.utc)
    payload={"sub":principal.user_id,"org":principal.organization_id,"role":principal.role.value,"iat":now,"exp":now+timedelta(minutes=expires_minutes)}
    return jwt.encode(payload,JWT_SECRET,algorithm=JWT_ALGORITHM)

def _decode_principal(credentials:HTTPAuthorizationCredentials | None)->Principal:
    if credentials is None: raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Authentication required")
    try:
        if _VERIFY_KEY is not None:
            from .department_token import verify
            payload=verify(credentials.credentials,_VERIFY_KEY,audience=_VERIFY_AUDIENCE)
        else:
            payload=jwt.decode(
                credentials.credentials,JWT_SECRET,algorithms=[JWT_ALGORITHM],
                options={"require":["sub","org","role","iat","exp"]},
            )
        for claim in ("sub","org","role"):
            value=payload[claim]
            if not isinstance(value,str) or not value or value.strip()!=value:
                raise ValueError("Invalid identity claim")
        for claim in ("iat","exp"):
            if type(payload[claim]) is not int:
                raise ValueError("Invalid timestamp claim")
        if payload["exp"]<=payload["iat"]:
            raise ValueError("Invalid token lifetime")
        return Principal(payload["sub"],payload["org"],Role(payload["role"]))
    except (jwt.InvalidTokenError,KeyError,ValueError,TypeError,OverflowError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid authentication token")

def current_principal(credentials:HTTPAuthorizationCredentials=Depends(bearer))->Principal:
    principal = _decode_principal(credentials)
    if principal.role in FOREST_ROLES:
        raise HTTPException(status_code=403, detail="Application domain access denied")
    return principal

def current_forest_principal(credentials:HTTPAuthorizationCredentials=Depends(bearer))->Principal:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Authentication required")
    runtime = os.environ.get("ARANYA_ENV")
    simulation = os.environ.get("ARANYA_SIMULATION")
    managed = runtime in {"staging","production"}
    issuer = os.environ.get("ARANYA_FOREST_IDENTITY_ISSUER")
    raw_keys = os.environ.get("ARANYA_FOREST_IDENTITY_VERIFY_KEYS")
    # The legacy HS256 token path is a synthetic test fixture only. Every
    # non-test Forest runtime must use the managed, database-resolved identity
    # path; missing or partial managed configuration is an availability error,
    # never a reason to downgrade authentication.
    legacy_test_profile = runtime == "test" and simulation == "true"
    if managed or issuer is not None or raw_keys is not None:
        if not issuer or not raw_keys:
            raise HTTPException(status_code=503,detail="Managed forest identity verification unavailable")
        try:
            import json
            def unique_pairs(pairs):
                result={}
                for key,value in pairs:
                    if key in result:
                        raise ValueError("Duplicate managed verification key")
                    result[key]=value
                return result
            keys=json.loads(raw_keys,object_pairs_hook=unique_pairs)
            from .managed_identity_token import trust_snapshot,verify_session
            from .managed_identity_resolution import make_resolver
            from .db import SessionLocal
            trust=trust_snapshot(issuer,"forest",keys)
            with SessionLocal() as db:
                principal=verify_session(credentials.credentials,trust,make_resolver(db))
            if principal.role not in FOREST_ROLES:
                raise HTTPException(status_code=403,detail="Application domain access denied")
            return principal
        except HTTPException:
            raise
        except (jwt.InvalidTokenError,KeyError,ValueError,TypeError,OverflowError):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                                detail="Invalid managed forest identity") from None
        except Exception:
            # Database, trust-loader and resolver failures deny access without
            # exposing infrastructure details or falling back to legacy HS256.
            raise HTTPException(status_code=503,
                                detail="Managed forest identity verification unavailable") from None
    if not legacy_test_profile:
        raise HTTPException(status_code=503,
                            detail="Managed forest identity verification is required")
    principal = _decode_principal(credentials)
    if principal.role not in FOREST_ROLES:
        raise HTTPException(status_code=403, detail="Application domain access denied")
    return principal

def require_permission(permission:str):
    def dependency(principal:Principal=Depends(current_principal))->Principal:
        if not allowed(principal,permission): raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Permission denied")
        return principal
    return Depends(dependency)
