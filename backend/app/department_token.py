"""Bounded verification-only Ed25519 profile for disposable department acceptance.

No signing capability, network key retrieval, production issuer or key rotation.
"""
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ISSUER='aranya-synthetic-issuer'
AUDIENCE='aranya-department-read-fixture'
DOSSIER_AUDIENCE='aranya-department-dossier-fixture'
KEY_ID='synthetic-ed25519-v1'
MAX_LIFETIME=300

def public_key(value):
    if not isinstance(value,str) or len(value)!=64 or any(c not in '0123456789abcdef' for c in value):
        raise RuntimeError('Invalid synthetic verification key')
    return Ed25519PublicKey.from_public_bytes(bytes.fromhex(value))

def verify(token,key,*,audience=AUDIENCE):
    if audience not in (AUDIENCE,DOSSIER_AUDIENCE):
        raise ValueError('Unknown synthetic verification audience')
    if not isinstance(token,str) or not 1<=len(token)<=8192:
        raise ValueError('Invalid token size')
    header=jwt.get_unverified_header(token)
    if header!={'alg':'EdDSA','kid':KEY_ID,'typ':'JWT'}:
        raise ValueError('Unexpected token header')
    payload=jwt.decode(token,key,algorithms=['EdDSA'],issuer=ISSUER,audience=audience,
        options={'require':['sub','org','role','iat','exp','iss','aud'],'strict_aud':True})
    if (type(payload['iat']) is not int or type(payload['exp']) is not int or
        not 0<payload['exp']-payload['iat']<=MAX_LIFETIME):
        raise ValueError('Invalid synthetic token lifetime')
    return payload
