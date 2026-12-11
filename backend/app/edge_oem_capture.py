"""Local-only OEM capture envelope for a bounded synthetic edge acquisition.

This is not a serial driver, telemetry source, or canonical ingestion packet.
Only the fixed server-owned fixture suite is eligible. Raw response bytes are
preserved here, including camera XML, and replayed through the closed registry.
No external device, path, URL, credential, or transport is accepted.
"""
from dataclasses import asdict
from hashlib import sha256
import re
from . import oem_interoperability as registry
from .dossier_diagnostics import fixture_arguments,SUITE
from . import wxt536_profile as weather

CONTRACT='ARANYA-ASU-EDGE-FIXTURE-CAPTURE/1'
_SCOPE=r'[A-Za-z0-9_-]{1,40}'
MAX_BYTES=65536

def _wire(value):
    if type(value) is bytes:
        return {'hex':value.hex(),'sha256':sha256(value).hexdigest()}
    if isinstance(value,weather.CapturedRead):
        return {'context':asdict(value.context),'response':_wire(value.response)}
    if type(value) is dict:
        return {k:_wire(v) for k,v in value.items()}
    if type(value) in (str,int) or value is None:
        return value
    raise ValueError('Unsupported fixture argument')

def capture(*,organization_id,unit_id,set_id,run,sequence,profiles):
    scope=dict(organization_id=organization_id,unit_id=unit_id,set_id=set_id,run=run)
    if any(type(v) is not str or not re.fullmatch(_SCOPE,v) for v in scope.values()):
        raise ValueError('Explicit synthetic scope required')
    if type(sequence) is not int or not 1<=sequence<=10000:
        raise ValueError('Invalid capture sequence')
    if type(profiles) is not list or not 1<=len(profiles)<=len(registry.PROFILES):
        raise ValueError('Bounded profile selection required')
    if any(type(k) is not str or k not in registry.PROFILES for k in profiles) or len(set(profiles))!=len(profiles):
        raise ValueError('Unknown or duplicate fixture profile')
    entries=[];raw=[]
    for key in sorted(profiles):
        p=registry.PROFILES[key]
        args=fixture_arguments(key)
        entries.append(dict(profile=key,equipment_function=p.function,arguments=args))
        raw.append(dict(profile=key,equipment_function=p.function,arguments=_wire(args)))
    manifest=registry.evaluate_set(entries)
    body=dict(contract=CONTRACT,fixture_suite=SUITE,scope=scope,sequence=sequence,
        raw_responses=raw,manifest=manifest,evidence_basis='BUILTIN_SYNTHETIC_ONLY',
        physical_units_tested=0,device_identity_verified=False,
        authenticated_capture=False,operational_ingestion_authorized=False,
        scientific_use_authorized=False,physical_activation_authorized=False)
    result={**body,'capture_sha256':registry.digest(body)}
    if len(registry.canonical(result).encode('ascii'))>MAX_BYTES:
        raise ValueError('Capture exceeds local evidence bound')
    return result

def verify_capture(value,*,organization_id,unit_id,set_id):
    """Exact replay of the versioned built-in fixture, not signature validation."""
    if type(value) is not dict:
        raise ValueError('Invalid capture')
    try:
        encoded=registry.canonical(value)
        if len(encoded.encode('ascii'))>MAX_BYTES:
            raise ValueError('Capture exceeds local evidence bound')
        scope=value['scope']
        if (scope['organization_id'],scope['unit_id'],scope['set_id'])!=(organization_id,unit_id,set_id):
            raise ValueError('Capture scope mismatch')
        rebuilt=capture(organization_id=organization_id,unit_id=unit_id,set_id=set_id,
            run=scope['run'],sequence=value['sequence'],
            profiles=[x['profile'] for x in value['raw_responses']])
        if registry.canonical(rebuilt)!=encoded:
            raise ValueError('Capture replay mismatch')
    except (KeyError,TypeError,AttributeError,RecursionError,OverflowError):
        raise ValueError('Invalid capture structure') from None
    return rebuilt
