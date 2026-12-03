"""Offline Victron SmartSolar 100/30 VE.Direct text block fixture.

Reference: VE.Direct Protocol 3.34, 14 April 2025. No serial I/O,
HEX mode, configuration or control. No physical power assurance.
"""
from hashlib import sha256
import re

PROFILE='VICTRON-SMARTSOLAR-100-30-TEXT-FIXTURE/1'
SOURCE='https://www.victronenergy.com/upload/documents/VE.Direct-Protocol-3.34.pdf'
STATES={0:'OFF',2:'FAULT',3:'BULK',4:'ABSORPTION',5:'FLOAT',7:'MANUAL_EQUALIZE',
        245:'STARTING',247:'AUTO_EQUALIZE',252:'EXTERNAL_CONTROL'}
# Bounds are conservative project parsing bounds, not electrical ratings.
MEASUREMENTS={'V':('battery_voltage','V',1000,0,1000000),
    'I':('reported_battery_current','A',1000,-1000000,1000000),
    'VPV':('panel_voltage','V',1000,0,1000000),
    'PPV':('panel_power','W',1,0,1000000)}

def parse_block(frame):
    """Strict single complete text block; checksum byte can be any byte."""
    if type(frame) is not bytes or not 15<=len(frame)<=2048:
        raise ValueError('Bounded text block required')
    marker=b'\r\nChecksum\t'
    if not frame.startswith(b'\r\n') or not frame[:-1].endswith(marker) or sum(frame)%256:
        raise ValueError('Text framing or checksum mismatch')
    content=frame[:-1-len(marker)]
    lines=content[2:].split(b'\r\n')
    if not 1<=len(lines)<=21:
        raise ValueError('Unsupported field count')
    fields={}
    for line in lines:
        if line.count(b'\t')!=1:
            raise ValueError('Invalid field separator')
        key,value=line.split(b'\t')
        if not re.fullmatch(rb'[A-Za-z0-9_#]{1,24}',key) or not re.fullmatch(rb'[ -~]{1,96}',value) or b':' in value:
            raise ValueError('Unsupported field syntax')
        name=key.decode('ascii')
        if name.lower()=='checksum' or name.upper() in fields:
            raise ValueError('Duplicate or premature checksum field')
        fields[name.upper()]=value.decode('ascii')
    return fields

def number(fields,key,lower,upper):
    value=fields.get(key)
    if value is None:return None
    if not re.fullmatch(r'-?[0-9]{1,10}',value):
        raise ValueError('Invalid numeric field')
    integer=int(value)
    if not lower<=integer<=upper:
        raise ValueError('Outside project parsing bounds')
    return integer

def decode_fixture(*,frame,expected_firmware,expected_serial):
    if (type(expected_firmware) is not str or not re.fullmatch(r'[0-9A-Za-z.-]{1,40}',expected_firmware)
            or type(expected_serial) is not str or not re.fullmatch(r'FIXTURE-[A-Za-z0-9-]{1,40}',expected_serial)):
        raise ValueError('Explicit synthetic identity required')
    fields=parse_block(frame)
    if (fields.get('PID','').upper()!='0XA056' or fields.get('FW')!=expected_firmware
            or fields.get('SER#')!=expected_serial):
        raise ValueError('Fixture identity mismatch')
    items=[]
    for key,(quantity,units,divisor,lower,upper) in MEASUREMENTS.items():
        value=number(fields,key,lower,upper)
        items.append(dict(quantity=quantity,unit=units,value=None if value is None else value/divisor,
            status='MISSING' if value is None else 'DECODED_SYNTHETIC'))
    state=number(fields,'CS',0,255)
    error=number(fields,'ERR',0,255)
    missing=[x['quantity'] for x in items if x['value'] is None]
    return dict(profile=PROFILE,source=SOURCE,source_revision='3.34',equipment_function='EQ09',
        model='SmartSolar MPPT 100/30',declared_firmware=expected_firmware,
        fixture_serial=expected_serial,items=items,missing_quantities=missing,
        charge_state_code=state,charge_state=STATES.get(state,'UNKNOWN'),
        reported_error_code=error,review_required=bool(missing or state not in STATES or state==2 or error!=0),
        response_hex=frame.hex(),response_sha256=sha256(frame).hexdigest(),
        ignored_fields=sorted(set(fields)-set(MEASUREMENTS)-{'PID','FW','SER#','CS','ERR'}),
        evidence_basis='SYNTHETIC_RESPONSE',checksum_authenticated=False,
        device_identity_verified=False,exact_firmware_verified=False,
        battery_state_of_charge_verified=False,battery_state_of_health_verified=False,
        power_continuity_verified=False,physical_acceptance_verified=False,
        physical_activation_authorized=False)
