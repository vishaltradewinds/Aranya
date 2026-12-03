import json
from hashlib import sha256
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.edge_oem_capture import capture
from app.oem_interoperability import PROFILES,canonical,digest
from app.signed_oem_diagnostics import sign_capture,verify_signed_capture,DOMAIN,MAX_PAYLOAD
from app.virtual_edge import SET_DOMAIN

SCOPE=dict(organization_id='synthetic-org',unit_id='synthetic-beat',set_id='asu-01')
IDENT=dict(actor_id='field-01',gateway_id='gateway-01',key_id='diagnostic-key-01')

@pytest.fixture
def signed():
    key=Ed25519PrivateKey.generate()
    record=capture(**SCOPE,run='test',sequence=1,profiles=list(PROFILES))
    packet=sign_capture(record,**SCOPE,**IDENT,private_key=key)
    return key,record,packet

def verify(packet,key,**overrides):
    return verify_signed_capture(packet,**{**SCOPE,**IDENT,'public_key':key.public_key(),**overrides})

def test_signed_fixture_with_independent_key(signed):
    key,record,packet=signed
    result=verify(packet,key)
    assert result['capture']==record
    assert result['payload_sha256']==sha256(bytes.fromhex(packet['payload_hex'])).hexdigest()
    assert result['signature_verified_with_supplied_key'] is True
    assert result['capture']['authenticated_capture'] is False
    for flag in ('credential_registry_checked','gateway_enrollment_verified','current_authorization_verified',
                 'physical_identity_verified','delivery_authorized','operational_ingestion_authorized',
                 'scientific_use_authorized','physical_activation_authorized'):
        assert result[flag] is False
    assert sign_capture(record,**SCOPE,**IDENT,private_key=key)==packet
    assert key.private_bytes_raw().hex() not in str(packet)

@pytest.mark.parametrize('field,value',[
    ('organization_id','other-org'),('unit_id','other-beat'),('set_id','other-set'),
    ('actor_id','other-actor'),('gateway_id','other-gateway'),('key_id','other-key'),
])
def test_independent_expected_identity(signed,field,value):
    key,_,packet=signed
    with pytest.raises(ValueError):verify(packet,key,**{field:value})

def test_wrong_key_and_wrong_domain(signed):
    key,_,packet=signed
    with pytest.raises(ValueError):verify(packet,Ed25519PrivateKey.generate())
    raw=bytes.fromhex(packet['payload_hex'])
    wrong={**packet,'signature_hex':key.sign(SET_DOMAIN+raw).hex()}
    with pytest.raises(ValueError):verify(wrong,key)
    with pytest.raises(ValueError):verify(packet,key,public_key=None)

@pytest.mark.parametrize('mutation',['extra','odd_hex','bad_hex','oversize','bad_signature','changed_payload'])
def test_bad_packet_rejected(signed,mutation):
    key,_,packet=signed
    packet=packet.copy()
    if mutation=='extra':packet['public_key']=key.public_key().public_bytes_raw().hex()
    elif mutation=='odd_hex':packet['payload_hex']='a'
    elif mutation=='bad_hex':packet['payload_hex']='gg'
    elif mutation=='oversize':packet['payload_hex']='00'*(MAX_PAYLOAD+1)
    elif mutation=='bad_signature':packet['signature_hex']='0'*128
    else:packet['payload_hex']='00'+packet['payload_hex'][2:]
    with pytest.raises(ValueError):verify(packet,key)

@pytest.mark.parametrize('mutation',['authority','raw','noncanonical','contract','extra'])
def test_valid_signature_cannot_promote_or_replace_fixture(signed,mutation):
    key,_,packet=signed
    body=json.loads(bytes.fromhex(packet['payload_hex']))
    record=body['capture']
    if mutation=='authority':record['operational_ingestion_authorized']=True
    elif mutation=='raw':record['raw_responses']=[]
    elif mutation=='contract':body['contract']='UNKNOWN/1'
    elif mutation=='extra':body['delivery_authorized']=True
    record['capture_sha256']=digest({k:v for k,v in record.items() if k!='capture_sha256'})
    raw=canonical(body).encode('ascii')
    if mutation=='noncanonical':raw=b' '+raw
    forged=dict(payload_hex=raw.hex(),signature_hex=key.sign(DOMAIN+raw).hex())
    with pytest.raises(ValueError):verify(forged,key)

def test_invalid_signing_scope_and_key(signed):
    key,record,_=signed
    for changes in ({'unit_id':'other-beat'},{'gateway_id':'../outside'},{'private_key':None}):
        with pytest.raises(ValueError):sign_capture(record,**{**SCOPE,**IDENT,'private_key':key,**changes})
