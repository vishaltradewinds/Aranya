from struct import pack
from hashlib import sha256
import pytest
from app.sps30_profile import crc8,decode_fixture,PROFILE


def protect(raw):
    return b''.join(raw[i:i+2]+bytes([crc8(raw[i:i+2])]) for i in range(0,len(raw),2))


READY=protect(bytes([0,1]))
WAIT=protect(bytes([0,0]))
VALUES=(1.25,2.5,4.0,10.0,50.0,60.0,70.0,80.0,90.0,0.5)
SAMPLE=protect(pack('>10f',*VALUES))


def inputs():
    return dict(address=0x69,ready_pointer=0x0202,measurement_pointer=0x0300,
        output_format=0x03,ready_response=READY,measurement_response=SAMPLE)


def test_crc_manufacturer_vector():
    assert crc8(bytes.fromhex('beef'))==0x92


def test_float_response_and_provenance():
    result=decode_fixture(**inputs())
    assert result['profile']==PROFILE and result['status']=='DECODED_SYNTHETIC'
    assert tuple(x['value'] for x in result['items'])==VALUES
    assert result['items'][1]['quantity']=='pm2_5_mass'
    assert result['items'][9]['unit']=='um'
    assert result['measurement_response_hex']==SAMPLE.hex()
    assert result['measurement_response_sha256']==sha256(SAMPLE).hexdigest()
    for flag in ('request_context_authenticated','device_identity_verified','exact_firmware_verified',
        'measurement_freshness_verified','field_instrument_qualified','scientific_use_authorized',
        'physical_acceptance_verified','physical_activation_authorized'):
        assert result[flag] is False


def test_no_new_sample_not_zero():
    result=decode_fixture(**{**inputs(),'ready_response':WAIT,'measurement_response':None})
    assert result['status']=='NO_NEW_SAMPLE' and result['items']==[]
    assert result['measurement_response_sha256'] is None
    assert result['physical_acceptance_verified'] is False


@pytest.mark.parametrize('index,value',[(0,float('nan')),(1,float('inf')),(2,-1.0),
    (3,1001.0),(4,3001.0),(9,-0.1)])
def test_outside_range_requires_review(index,value):
    values=list(VALUES);values[index]=value
    result=decode_fixture(**{**inputs(),'measurement_response':protect(pack('>10f',*values))})
    assert result['status']=='REVIEW_REQUIRED'
    assert result['items'][index]['value'] is None
    assert result['items'][index]['status']=='OUTSIDE_PROFILE_RANGE'


@pytest.mark.parametrize('key,value',[
    ('address',0x68),('ready_pointer',0x0300),('measurement_pointer',0x0202),
    ('output_format',0x05),('address',True),
    ('ready_response',protect(bytes([0,2]))),
    ('ready_response',protect(bytes([1,1]))),
    ('ready_response',WAIT),
    ('ready_response',READY[:2]),
    ('measurement_response',SAMPLE[:-1]),
    ('measurement_response',SAMPLE[:-1]+bytes([SAMPLE[-1]^1])),
    ('measurement_response',None),
])
def test_bad_context_or_frame_rejected(key,value):
    with pytest.raises(ValueError):decode_fixture(**{**inputs(),key:value})
