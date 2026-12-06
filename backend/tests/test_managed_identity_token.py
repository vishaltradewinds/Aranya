import time
from dataclasses import replace
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.auth import Role
from app.managed_identity_token import AUDIENCES,CurrentIdentity,trust_snapshot,verify_session

ISSUER="https://issuer.example.test/identity"
def raw(k):return k.public_key().public_bytes_raw().hex()
def claims(domain="economy"):
    now=int(time.time())
    return dict(sub="user",org="org",role="FOREST_FIELD" if domain=="forest" else "PRODUCER",
                domain=domain,epoch=3,iat=now,exp=now+120,iss=ISSUER,aud=AUDIENCES[domain])
def sign(k,p,kid="k1",**headers):
    return jwt.encode(p,k,algorithm="EdDSA",headers={"kid":kid,**headers})
def account(domain="economy"):
    return CurrentIdentity("user","org",Role.FOREST_FIELD if domain=="forest" else Role.PRODUCER,domain,3,True)
def lookup(value):
    return lambda sub,org,domain:value

@pytest.mark.parametrize("domain",["forest","economy"])
def test_valid_current_identity(domain):
    k=Ed25519PrivateKey.generate()
    p=verify_session(sign(k,claims(domain)),trust_snapshot(ISSUER,domain,{"k1":raw(k)}),lookup(account(domain)))
    assert p.identity_epoch==3 and p.session_expires>int(time.time())

@pytest.mark.parametrize("change",[
    {"epoch":True},{"epoch":-1},{"epoch":"3"},{"epoch":2147483648},
    {"domain":"forest"},{"role":"FOREST_FIELD"},{"role":"UNKNOWN"},{"org":" org"},
    {"iss":"https://other.example.test"},{"aud":AUDIENCES["forest"]},
    {"aud":[AUDIENCES["economy"]]},{"extra":"unexpected"},{"iat":True},{"exp":1},
])
def test_invalid_claim(change):
    k=Ed25519PrivateKey.generate()
    with pytest.raises((ValueError,jwt.InvalidTokenError)):
        verify_session(sign(k,{**claims(),**change}),trust_snapshot(ISSUER,"economy",{"k1":raw(k)}),lookup(account()))

@pytest.mark.parametrize("change",[{"epoch":4},{"active":False},{"organization_id":"other"},{"role":Role.ADMIN},
                                   {"domain":"forest"},{"user_id":"other"},{"epoch":True}])
def test_current_account_mismatch(change):
    k=Ed25519PrivateKey.generate()
    with pytest.raises(ValueError):
        verify_session(sign(k,claims()),trust_snapshot(ISSUER,"economy",{"k1":raw(k)}),lookup(replace(account(),**change)))

def test_absent_account_and_missing_epoch():
    k=Ed25519PrivateKey.generate(); t=trust_snapshot(ISSUER,"economy",{"k1":raw(k)})
    with pytest.raises(ValueError):verify_session(sign(k,claims()),t,lookup(None))
    p=claims();del p["epoch"]
    with pytest.raises(jwt.InvalidTokenError):verify_session(sign(k,p),t,lookup(account()))

def test_rotation_and_no_legacy_fallback():
    a,b=Ed25519PrivateKey.generate(),Ed25519PrivateKey.generate()
    both=trust_snapshot(ISSUER,"economy",{"k1":raw(a),"k2":raw(b)})
    retired=trust_snapshot(ISSUER,"economy",{"k2":raw(b)})
    old,new=sign(a,claims()),sign(b,claims(),"k2")
    assert verify_session(old,both,lookup(account()))
    assert verify_session(new,retired,lookup(account()))
    for token in (old,sign(b,claims(),"k2",jku="https://other.example.test"),jwt.encode(claims(),"s"*32,algorithm="HS256",headers={"kid":"k2"})):
        with pytest.raises((ValueError,jwt.InvalidTokenError)):verify_session(token,retired,lookup(account()))

@pytest.mark.parametrize("issuer",["http://issuer.example.test","https://localhost","https://user@issuer.example.test","https://issuer.example.test?x=y"])
def test_invalid_issuer(issuer):
    with pytest.raises(ValueError):trust_snapshot(issuer,"economy",{"k1":raw(Ed25519PrivateKey.generate())})

def test_bad_trust_snapshot():
    k=raw(Ed25519PrivateKey.generate())
    for keys in ({},{"k1":k,"k2":k},{"k1":"private-key"},{"bad key":k}):
        with pytest.raises(ValueError):trust_snapshot(ISSUER,"economy",keys)
    with pytest.raises(ValueError):trust_snapshot(ISSUER,"combined_lab",{"k1":k})
