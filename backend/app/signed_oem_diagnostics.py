"""Domain-separated signing of local OEM fixture evidence.

A signature proves possession of the supplied key, not gateway enrollment,
physical device identity, current authorization, or operational ingestion.
The verifier MUST receive its expected key and scope from a trusted caller.
No network, credential registry, key storage or delivery endpoint here.
"""
from hashlib import sha256
import json
import re
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from .edge_oem_capture import verify_capture,MAX_BYTES
from .oem_interoperability import canonical

CONTRACT='ARANYA-ASU-SIGNED-EDGE-DIAGNOSTICS/1'
DOMAIN=b'ARANYA/edge-diagnostic-fixture/v1\x00'
MAX_PAYLOAD=MAX_BYTES+2048
_SCOPE=r'[A-Za-z0-9_-]{1,40}'
_KEY=r'[a-z0-9-]{1,36}'

def _identity(actor_id,gateway_id,key_id):
    if (any(type(v) is not str or not re.fullmatch(_SCOPE,v) for v in (actor_id,gateway_id))
            or type(key_id) is not str or not re.fullmatch(_KEY,key_id)):
        raise ValueError('Invalid synthetic gateway identity')
    return dict(actor_id=actor_id,gateway_id=gateway_id,key_id=key_id)

def sign_capture(capture,*,organization_id,unit_id,set_id,actor_id,gateway_id,key_id,private_key):
    identity=_identity(actor_id,gateway_id,key_id)
    if not isinstance(private_key,Ed25519PrivateKey):
        raise ValueError('Explicit Ed25519 signing key required')
    record=verify_capture(capture,organization_id=organization_id,unit_id=unit_id,set_id=set_id)
    body=dict(contract=CONTRACT,**identity,capture=record)
    raw=canonical(body).encode('ascii')
    if len(raw)>MAX_PAYLOAD:
        raise ValueError('Signed diagnostic payload too large')
    return dict(payload_hex=raw.hex(),signature_hex=private_key.sign(DOMAIN+raw).hex())

def verify_signed_capture(packet,*,organization_id,unit_id,set_id,actor_id,gateway_id,key_id,public_key):
    """Validate with an independently supplied key; do not trust packet identity."""
    identity=_identity(actor_id,gateway_id,key_id)
    if not isinstance(public_key,Ed25519PublicKey):
        raise ValueError('Explicit trusted verification key required')
    if type(packet) is not dict or set(packet)!={'payload_hex','signature_hex'}:
        raise ValueError('Invalid signed diagnostic envelope')
    raw_hex=packet['payload_hex'];sig=packet['signature_hex']
    if (type(raw_hex) is not str or not 2<=len(raw_hex)<=2*MAX_PAYLOAD
            or len(raw_hex)%2 or not re.fullmatch(r'[0-9a-f]+',raw_hex)
            or type(sig) is not str or not re.fullmatch(r'[0-9a-f]{128}',sig)):
        raise ValueError('Invalid signed diagnostic encoding')
    raw=bytes.fromhex(raw_hex)
    try:
        public_key.verify(bytes.fromhex(sig),DOMAIN+raw)
    except InvalidSignature:
        raise ValueError('Diagnostic signature invalid') from None
    try:
        body=json.loads(raw)
        if type(body) is not dict or set(body)!={'contract','actor_id','gateway_id','key_id','capture'}:
            raise ValueError('Invalid signed diagnostic payload')
        if canonical(body).encode('ascii')!=raw or body['contract']!=CONTRACT:
            raise ValueError('Noncanonical or unsupported diagnostic contract')
        if any(body[k]!=v for k,v in identity.items()):
            raise ValueError('Gateway identity mismatch')
        capture=verify_capture(body['capture'],organization_id=organization_id,unit_id=unit_id,set_id=set_id)
    except (TypeError,KeyError,AttributeError,RecursionError,UnicodeError,OverflowError):
        raise ValueError('Invalid signed diagnostic structure') from None
    return dict(contract=CONTRACT,**identity,capture=capture,
        payload_sha256=sha256(raw).hexdigest(),signature_verified_with_supplied_key=True,
        credential_registry_checked=False,gateway_enrollment_verified=False,
        current_authorization_verified=False,physical_identity_verified=False,
        delivery_authorized=False,operational_ingestion_authorized=False,
        scientific_use_authorized=False,physical_activation_authorized=False)
