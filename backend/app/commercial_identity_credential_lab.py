"""Disposable proof-to-session contract; not an authentication service.

Caller-controlled clock, process-memory challenge store and ephemeral keys are
qualification mechanisms only. No main application mount or production issuer.
"""
from dataclasses import dataclass
from hashlib import sha256
from threading import Lock
from secrets import token_hex
import time
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey,Ed25519PrivateKey
from .commercial_identity_token import ISSUER,AUDIENCE,verify as verify_session
from .department_token import KEY_ID,MAX_LIFETIME
from .commercial_identity_invitation import ONBOARDING_ROLES

PROVIDER_ISSUER="aranya-proof-provider-lab"
PROVIDER_AUDIENCE="aranya-credential-exchange-lab"
PROVIDER_KID="synthetic-proof-v1"
CLAIMS={"iss","aud","sub","binding","nonce","iat","exp","purpose"}
TTL=120

@dataclass(frozen=True)
class CurrentAccount:
    user_id:str
    organization_id:str
    role:str
    active:bool
    epoch:int
    identity_binding:str
    domain:str
    proof_current:bool

def binding_valid(value):
    return isinstance(value,str) and len(value)==64 and all(c in "0123456789abcdef" for c in value)

def verify_provider(assertion,key,*,now):
    if not isinstance(key,Ed25519PublicKey) or not isinstance(assertion,str) or not 1<=len(assertion)<=8192:
        raise ValueError("Invalid proof assertion")
    if jwt.get_unverified_header(assertion)!={"alg":"EdDSA","kid":PROVIDER_KID,"typ":"JWT"}:
        raise ValueError("Unexpected proof header")
    claims=jwt.decode(assertion,key,algorithms=["EdDSA"],issuer=PROVIDER_ISSUER,audience=PROVIDER_AUDIENCE,
                      options={"require":list(CLAIMS),"strict_aud":True,"verify_exp":False,"verify_iat":False})
    if set(claims)!=CLAIMS or claims["purpose"]!="SESSION_EXCHANGE":
        raise ValueError("Unexpected proof claim")
    if (type(claims["iat"]) is not int or type(claims["exp"]) is not int
        or not claims["iat"]<=now<claims["exp"] or not 0<claims["exp"]-claims["iat"]<=TTL
        or not binding_valid(claims["binding"]) or not binding_valid(claims["nonce"])
        or not isinstance(claims["sub"],str) or not 1<=len(claims["sub"])<=256
        or claims["sub"]!=claims["sub"].strip()):
        raise ValueError("Invalid proof claims")
    return claims

class ExchangeLab:
    """Bounded in-memory challenge lab; restart loses state, never deploy."""
    def __init__(self,provider_key,session_key,lookup,*,clock=None,capacity=128):
        if not isinstance(provider_key,Ed25519PublicKey) or not isinstance(session_key,Ed25519PrivateKey):
            raise ValueError("Explicit independent keys required")
        if provider_key.public_bytes_raw()==session_key.public_key().public_bytes_raw():
            raise ValueError("Provider and session keys must differ")
        if type(capacity) is not int or not 1<=capacity<=1024:
            raise ValueError("Invalid capacity")
        self._provider=provider_key
        self._signer=session_key
        self._lookup=lookup
        self._clock=clock or (lambda:int(time.time()))
        self._capacity=capacity
        self._lock=Lock()
        self._pending={}

    def challenge(self):
        with self._lock:
            now=self._clock()
            self._pending={n:e for n,e in self._pending.items() if e>now}
            if len(self._pending)>=self._capacity:
                raise ValueError("Challenge capacity reached")
            nonce=token_hex(32)
            self._pending[sha256(nonce.encode()).hexdigest()]=now+TTL
            return {"nonce":nonce,"expires_at":now+TTL,"production_authorized":False}

    def exchange(self,assertion):
        with self._lock:
            now=self._clock()
            claims=verify_provider(assertion,self._provider,now=now)
            nonce=sha256(claims["nonce"].encode()).hexdigest()
            if self._pending.get(nonce,0)<=now:
                raise ValueError("Challenge unavailable")
            # Trusted provider subject/binding resolution. Never accept a role,
            # organization, user ID or epoch from a caller-supplied session body.
            account=self._lookup(claims["sub"],claims["binding"])
            if (not isinstance(account,CurrentAccount) or account.active is not True
                or account.proof_current is not True or account.domain!="COMMERCIAL"
                or account.role not in ONBOARDING_ROLES or account.identity_binding!=claims["binding"]
                or not isinstance(account.user_id,str) or not 1<=len(account.user_id)<=40
                or not isinstance(account.organization_id,str) or not 1<=len(account.organization_id)<=40
                or type(account.epoch) is not int or not 0<=account.epoch<=2147483647):
                raise ValueError("Current enrolled account required")
            # Sign before consumption; exceptions cannot consume an otherwise
            # valid challenge. Lock serializes concurrent exchange in this lab.
            token=jwt.encode(dict(sub=account.user_id,org=account.organization_id,role=account.role,
                epoch=account.epoch,iat=now,exp=now+MAX_LIFETIME,iss=ISSUER,aud=AUDIENCE),
                self._signer,algorithm="EdDSA",headers={"kid":KEY_ID})
            del self._pending[nonce]
            return {"access_token":token,"expires_at":now+MAX_LIFETIME,"production_authorized":False}
