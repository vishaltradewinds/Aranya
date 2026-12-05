"""Diagnostic-only delivery contract; no arbitrary destination or live authority.

A trusted transport must authenticate the server. Receipt matching alone is
not transport authentication. The local lab uses loopback or an in-process
API transport. No operational data, credentials or private keys are stored.
"""
from datetime import datetime,timedelta
from hashlib import sha256
from .signed_oem_diagnostics import verify_signed_capture,MAX_PAYLOAD
from .oem_interoperability import canonical
from .virtual_edge import ReceiptError

MAX_ENVELOPE=2*MAX_PAYLOAD+4096

def checked_packet(packet,*,scope,gateway_id,key_id,public_key,source):
    result=verify_signed_capture(packet,organization_id=scope['organization'],
        unit_id=scope['unit'],set_id=scope['set_id'],actor_id=scope['actor'],
        gateway_id=gateway_id,key_id=key_id,public_key=public_key)
    if canonical(result['capture'])!=canonical(source):
        raise ValueError('Signed packet differs from retained source')
    return dict(organization_id=scope['organization'],unit_id=scope['unit'],
        set_id=scope['set_id'],actor_id=scope['actor'],gateway_id=gateway_id,
        key_id=key_id,run=source['scope']['run'],sequence=source['sequence'],
        payload_sha256=result['payload_sha256'],capture_sha256=source['capture_sha256'])

def path_for(expected):
    # Scope and key syntax already checked by signed capture verification.
    return '/api/v1/forest/units/'+expected['unit_id']+'/asu-sets/'+expected['set_id']+'/gateway-keys/'+expected['key_id']+'/diagnostics'

def validate_diagnostic_receipt(expected,status,receipt):
    fixed=dict(status='DIAGNOSTIC_FIXTURE_ONLY',simulated=True,
        credential_registry_checked=True,current_authorization_verified=True,
        physical_units_tested=0,observation_id=None,operational_ingestion_authorized=False,
        scientific_use_authorized=False,physical_activation_authorized=False)
    required={**expected,**fixed}
    if (type(status) is not int or status not in (200,201) or type(receipt) is not dict
            or set(receipt)!=set(required)|{'received_at'}
            or any(type(receipt[k]) is not type(v) or receipt[k]!=v for k,v in required.items())):
        raise ReceiptError('Diagnostic receipt scope or evidence mismatch')
    try:
        stamp=receipt['received_at']
        if type(stamp) is not str or len(stamp)>40:
            raise ValueError('Invalid receipt time')
        dt=datetime.fromisoformat(stamp)
        if dt.utcoffset()!=timedelta(0):
            raise ValueError('UTC receipt time required')
    except (ValueError,TypeError,OverflowError):
        raise ReceiptError('Diagnostic receipt timestamp invalid') from None
    return receipt

def checked_local_json(body,checksum,*,limit):
    import json
    if (type(body) is not str or not 1<=len(body)<=limit or not body.isascii()
            or sha256(body.encode('ascii')).hexdigest()!=checksum):
        raise ValueError('Local diagnostic evidence integrity failure')
    result=json.loads(body)
    if canonical(result)!=body:
        raise ValueError('Noncanonical local evidence')
    return result
