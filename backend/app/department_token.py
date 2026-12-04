"""Bounded verification-only Ed25519 profile for disposable department acceptance.

No signing capability, network key retrieval or production issuer.
Optional immutable two-key trust snapshot for synthetic rollover qualification.
"""
import json
from dataclasses import dataclass
from types import MappingProxyType
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ISSUER='aranya-synthetic-issuer'
AUDIENCE='aranya-department-read-fixture'
DOSSIER_AUDIENCE='aranya-department-dossier-fixture'
KEY_ID='synthetic-ed25519-v1'
NEXT_KEY_ID='synthetic-ed25519-v2'
MAX_LIFETIME=300

def public_key(value):
    if not isinstance(value,str) or len(value)!=64 or any(c not in '0123456789abcdef' for c in value):
        raise RuntimeError('Invalid synthetic verification key')
    return Ed25519PublicKey.from_public_bytes(bytes.fromhex(value))

@dataclass(frozen=True)
class VerificationKeys:
    """Fixed trust snapshot; operator replacement requires process restart."""
    keys: object

def verification_keys(raw):
    # A single v1 raw key remains the existing fixture format. A JSON object
    # admits exactly one or two distinct named public keys. No remote sources.
    if not isinstance(raw,str) or len(raw)>512:
        raise RuntimeError('Invalid synthetic trust snapshot')
    if not raw.startswith('{'):
        return VerificationKeys(MappingProxyType({KEY_ID:public_key(raw)}))
    def unique_pairs(pairs):
        result={}
        for name,value in pairs:
            if name in result:
                raise ValueError('Duplicate verification key ID')
            result[name]=value
        return result
    try:
        data=json.loads(raw,object_pairs_hook=unique_pairs)
        if (not isinstance(data,dict) or not 1<=len(data)<=2
            or not set(data)<={KEY_ID,NEXT_KEY_ID}
            or any(not isinstance(v,str) for v in data.values())
            or len(set(data.values()))!=len(data)):
            raise ValueError('Invalid verification key inventory')
        return VerificationKeys(MappingProxyType({name:public_key(value) for name,value in data.items()}))
    except (ValueError,TypeError,RuntimeError,RecursionError):
        raise RuntimeError('Invalid synthetic trust snapshot') from None

def verify(token,key,*,audience=AUDIENCE):
    if audience not in (AUDIENCE,DOSSIER_AUDIENCE):
        raise ValueError('Unknown synthetic verification audience')
    if not isinstance(token,str) or not 1<=len(token)<=8192:
        raise ValueError('Invalid token size')
    header=jwt.get_unverified_header(token)
    kid=header.get('kid')
    if (not isinstance(kid,str) or kid not in (KEY_ID,NEXT_KEY_ID)
        or header!={'alg':'EdDSA','kid':kid,'typ':'JWT'}):
        raise ValueError('Unexpected token header')
    if isinstance(key,VerificationKeys):
        selected=key.keys.get(kid)
        if selected is None:
            raise ValueError('Untrusted verification key ID')
    elif kid==KEY_ID:
        selected=key
    else:
        raise ValueError('Untrusted verification key ID')
    payload=jwt.decode(token,selected,algorithms=['EdDSA'],issuer=ISSUER,audience=audience,
        options={'require':['sub','org','role','iat','exp','iss','aud'],'strict_aud':True})
    if (type(payload['iat']) is not int or type(payload['exp']) is not int or
        not 0<payload['exp']-payload['iat']<=MAX_LIFETIME):
        raise ValueError('Invalid synthetic token lifetime')
    return payload
