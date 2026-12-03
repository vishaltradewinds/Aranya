"""Offline SPS30 I2C float response fixture decoder.

Sensirion SPS30 datasheet v2.0 D1 June 2023, sections 1.1, 4.3, 6.2,
6.3.3 and 6.3.4. No I2C operations or sensor configuration.
"""
from hashlib import sha256
from math import isfinite
from struct import unpack

PROFILE='SENSIRION-SPS30-I2C-FLOAT-FIXTURE/1'
SOURCE='https://sensirion.com/file/datasheet_sps30'
QUANTITIES=(
    ('pm1_mass','ug/m3',1000),('pm2_5_mass','ug/m3',1000),
    ('pm4_mass','ug/m3',1000),('pm10_mass','ug/m3',1000),
    ('pm0_5_number','count/cm3',3000),('pm1_number','count/cm3',3000),
    ('pm2_5_number','count/cm3',3000),('pm4_number','count/cm3',3000),
    ('pm10_number','count/cm3',3000),('typical_particle_size','um',None),
)

def crc8(word):
    if type(word) is not bytes or len(word)!=2:
        raise ValueError('Two data bytes required')
    crc=255
    for byte in word:
        crc^=byte
        for _ in range(8):
            crc=((crc<<1)^(0x31 if crc&0x80 else 0))&255
    return crc

def payload(response,size):
    if type(response) is not bytes or len(response)!=size:
        raise ValueError('Unexpected protected response length')
    words=[]
    for i in range(0,size,3):
        word=response[i:i+2]
        if crc8(word)!=response[i+2]:
            raise ValueError('I2C response checksum mismatch')
        words.append(word)
    return b''.join(words)

def decode_fixture(*,address,ready_pointer,measurement_pointer,output_format,ready_response,measurement_response=None):
    # Pointer, address and format are declared transaction context; not
    # contained in the returned payload or authenticated by CRC.
    if (any(type(v) is not int for v in (address,ready_pointer,measurement_pointer,output_format))
            or (address,ready_pointer,measurement_pointer,output_format)!=(0x69,0x0202,0x0300,0x03)):
        raise ValueError('Unexpected fixture read context')
    ready=payload(ready_response,3)
    if ready not in (b'\x00\x00',b'\x00\x01'):
        raise ValueError('Invalid data-ready flag')
    result=dict(profile=PROFILE,source=SOURCE,source_revision='2.0-D1-2023-06',
        equipment_function='EQ03',component='SPS30',evidence_basis='SYNTHETIC_RESPONSE',
        data_ready=ready==b'\x00\x01',ready_response_hex=ready_response.hex(),
        ready_response_sha256=sha256(ready_response).hexdigest(),
        measurement_response_hex=None,measurement_response_sha256=None,items=[],
        request_context_authenticated=False,device_identity_verified=False,
        exact_firmware_verified=False,measurement_freshness_verified=False,
        field_instrument_qualified=False,scientific_use_authorized=False,physical_acceptance_verified=False,
        physical_activation_authorized=False)
    if not result['data_ready']:
        if measurement_response is not None:
            raise ValueError('Sample provided without ready flag')
        result['status']='NO_NEW_SAMPLE'
        return result
    values=unpack('>10f',payload(measurement_response,60))
    for (quantity,units,upper),value in zip(QUANTITIES,values):
        valid=isfinite(value) and value>=0 and (upper is None or value<=upper)
        result['items'].append(dict(quantity=quantity,unit=units,
            value=value if valid else None,status='DECODED_SYNTHETIC' if valid else 'OUTSIDE_PROFILE_RANGE'))
    result.update(status='DECODED_SYNTHETIC' if all(x['value'] is not None for x in result['items']) else 'REVIEW_REQUIRED',
        measurement_response_hex=measurement_response.hex(),
        measurement_response_sha256=sha256(measurement_response).hexdigest())
    return result
