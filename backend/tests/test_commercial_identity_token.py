"""Synthetic public-key verification contract, not production issuer acceptance."""
import json
import time
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from app.commercial_identity_token import verify, verification_keys, ISSUER, AUDIENCE
from app.department_token import KEY_ID, NEXT_KEY_ID


def raw(key):
    return key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def claims():
    now=int(time.time())
    return dict(sub="u",org="o",role="PRODUCER",epoch=3,iat=now,exp=now+120,iss=ISSUER,aud=AUDIENCE)


def signed(key,payload,kid=KEY_ID,**headers):
    return jwt.encode(payload,key,algorithm="EdDSA",headers={"kid":kid,**headers})


def test_public_key_only():
    key=Ed25519PrivateKey.generate()
    snapshot=verification_keys(raw(key))
    assert verify(signed(key,claims()),snapshot)["epoch"]==3
    with pytest.raises((ValueError,jwt.InvalidTokenError)):
        verify(signed(Ed25519PrivateKey.generate(),claims()),snapshot)


@pytest.mark.parametrize("change",[
    {"epoch":True},{"epoch":-1},{"epoch":"3"},{"epoch":2147483648},
    {"role":"FOREST_FIELD"},{"role":"UNKNOWN"},{"sub":""},{"org":" o"},
    {"aud":"aranya-department-read-fixture"},{"aud":[AUDIENCE]},
    {"iss":"aranya-synthetic-issuer"},{"exp":1},{"iat":True},
    {"extra":"not-allowed"},
])
def test_invalid_claim(change):
    key=Ed25519PrivateKey.generate()
    with pytest.raises((ValueError,jwt.InvalidTokenError)):
        verify(signed(key,{**claims(),**change}),verification_keys(raw(key)))


def test_missing_epoch():
    key=Ed25519PrivateKey.generate()
    payload=claims()
    del payload["epoch"]
    with pytest.raises(jwt.InvalidTokenError):
        verify(signed(key,payload),verification_keys(raw(key)))


def test_rollover_and_retirement():
    a,b=Ed25519PrivateKey.generate(),Ed25519PrivateKey.generate()
    both=verification_keys(json.dumps({KEY_ID:raw(a),NEXT_KEY_ID:raw(b)}))
    retired=verification_keys(json.dumps({NEXT_KEY_ID:raw(b)}))
    old,new=signed(a,claims()),signed(b,claims(),NEXT_KEY_ID)
    assert verify(old,both) and verify(new,both)
    assert verify(new,retired)
    with pytest.raises(ValueError):
        verify(old,retired)


def test_reject_untrusted_header_and_hmac():
    key=Ed25519PrivateKey.generate()
    snapshot=verification_keys(raw(key))
    for token in (signed(key,claims(),"unknown"),signed(key,claims(),jku="https://invalid.example"),
                  jwt.encode(claims(),"a"*32,algorithm="HS256",headers={"kid":KEY_ID})):
        with pytest.raises((ValueError,jwt.InvalidTokenError)):
            verify(token,snapshot)
