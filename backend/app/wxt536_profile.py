"""Offline WXT536 mapping from Vaisala WXT530 guide M211840EN-G.

Only caller-supplied synthetic responses, not an operational serial driver.
No firmware approval, sensor health or wildfire inference.
"""
from dataclasses import dataclass
from hashlib import sha256
from .modbus_read_adapter import ReadContext,decode_rtu

PROFILE='VAISALA-WXT536-M211840EN-G-RTU/1'
SOURCE='https://docs.vaisala.com/r/M211840EN-G/en-US/GUID-7430D9C0-AC3F-4FD7-994E-2608A5966012/GUID-0448D1A6-416A-4E37-AA1E-7A61778ADCB7'
# Zero-based input register addresses, engineering divisor, signedness,
# documented raw limits and unavailable sentinel.
REGISTERS={
    'relative_humidity':(0x000a,10,True,0,1000,32767,'%RH'),
    'air_temperature':(0x001f,10,True,-500,600,32767,'degC'),
    'wind_speed':(0x002a,10,True,0,750,32767,'m/s'),
    'wind_direction':(0x0012,10,True,0,3599,32767,'deg'),
    'air_pressure':(0x004f,10,True,3000,12000,32767,'hPa'),
    'rain_absolute_counter':(0x0030,100,False,0,65530,65535,'mm'),
    'wind_quality':(0x001a,1,False,0,100,65535,'%'),
}
@dataclass(frozen=True)
class CapturedRead:
    context:ReadContext
    response:bytes

def _word(capture,unit,address):
    if not isinstance(capture,CapturedRead) or capture.context!=ReadContext(unit,4,address,1):
        raise ValueError('Exact read context required')
    return decode_rtu(capture.response,capture.context)[0]

def decode_fixture(*,identity:CapturedRead,samples:dict):
    """Decode a synthetic response set; context is declared, not echoed by RTU.

    No differential rainfall reads, counter resets, holding-register writes,
    or automatic normalization into the existing signed synthetic channels.
    """
    if not isinstance(identity,CapturedRead) or not isinstance(identity.context,ReadContext):
        raise ValueError('Missing identification context')
    if type(samples) is not dict or not samples or not set(samples)<=set(REGISTERS):
        raise ValueError('Unsupported sample selection')
    unit=identity.context.unit
    ident=_word(identity,unit,0)
    if ident>>8!=6:
        raise ValueError('Not a WXT536 identification response')
    items=[]
    for name in REGISTERS:
        if name not in samples:continue
        address,divisor,signed,lower,upper,sentinel,units=REGISTERS[name]
        capture=samples[name]
        word=_word(capture,unit,address)
        raw=word-65536 if signed and word>=32768 else word
        status='DECODED_SYNTHETIC'
        if word==sentinel:status='UNAVAILABLE'
        elif not lower<=raw<=upper:status='OUT_OF_RANGE'
        elif name=='rain_absolute_counter' and raw==upper:status='COUNTER_SATURATED'
        items.append(dict(quantity=name,address=address,raw_word=word,unit=units,
            value=raw/divisor if status=='DECODED_SYNTHETIC' else None,status=status,
            response_hex=capture.response.hex(),response_sha256=sha256(capture.response).hexdigest()))
    return dict(profile=PROFILE,equipment_function='EQ02',source=SOURCE,source_revision='M211840EN-G',
        unit_address=unit,model='WXT536',software_version_suffix=ident&255,
        identification_response_hex=identity.response.hex(),items=items,
        missing_quantities=[name for name in REGISTERS if name not in samples],
        evidence_basis='SYNTHETIC_RESPONSE',request_context_verified_on_wire=False,
        exact_firmware_verified=False,physical_acceptance_verified=False,
        scientific_use_authorized=False,physical_activation_authorized=False)
