from struct import pack
import pytest
from app.modbus_read_adapter import ReadContext,crc16
from app.wxt536_profile import CapturedRead,decode_fixture,PROFILE


def capture(address,value,unit=7,function=4):
    data=pack('>BBBH',unit,function,2,value)
    return CapturedRead(ReadContext(unit,function,address,1),data+crc16(data).to_bytes(2,'little'))


IDENT=capture(0,0x0612)


def test_documented_metric_decode_and_raw_provenance():
    samples={'air_temperature':capture(0x1f,65524),'relative_humidity':capture(0xa,450),
        'wind_speed':capture(0x2a,123),'wind_direction':capture(0x12,3599),
        'air_pressure':capture(0x4f,10132),'rain_absolute_counter':capture(0x30,1234),
        'wind_quality':capture(0x1a,98)}
    result=decode_fixture(identity=IDENT,samples=samples)
    assert result['profile']==PROFILE and result['software_version_suffix']==18
    assert result['missing_quantities']==[]
    items={x['quantity']:x for x in result['items']}
    assert [items[k]['value'] for k in samples]==[-1.2,45.0,12.3,359.9,1013.2,12.34,98.0]
    from hashlib import sha256
    for key,source in samples.items():
        assert items[key]['response_hex']==source.response.hex()
        assert items[key]['response_sha256']==sha256(source.response).hexdigest()
    for flag in ('request_context_verified_on_wire','exact_firmware_verified','physical_acceptance_verified',
                 'scientific_use_authorized','physical_activation_authorized'):
        assert result[flag] is False


@pytest.mark.parametrize('quantity,address,raw,status',[
    ('air_temperature',0x1f,32767,'UNAVAILABLE'),
    ('air_temperature',0x1f,601,'OUT_OF_RANGE'),
    ('air_temperature',0x1f,65035,'OUT_OF_RANGE'),
    ('relative_humidity',0xa,1001,'OUT_OF_RANGE'),
    ('wind_speed',0x2a,751,'OUT_OF_RANGE'),
    ('wind_direction',0x12,3600,'OUT_OF_RANGE'),
    ('rain_absolute_counter',0x30,65535,'UNAVAILABLE'),
    ('rain_absolute_counter',0x30,65530,'COUNTER_SATURATED'),
    ('wind_quality',0x1a,101,'OUT_OF_RANGE'),
])
def test_invalid_and_unavailable_not_zero(quantity,address,raw,status):
    result=decode_fixture(identity=IDENT,samples={quantity:capture(address,raw)})
    assert result['items'][0]['status']==status
    assert result['items'][0]['value'] is None
    assert len(result['missing_quantities'])==6


@pytest.mark.parametrize('identity,samples',[
    (capture(0,0x0512),{'air_temperature':capture(0x1f,123)}),
    (IDENT,{'air_temperature':capture(0x20,123)}),
    (IDENT,{'air_temperature':capture(0x1f,123,unit=8)}),
    (IDENT,{'air_temperature':capture(0x1f,123,function=3)}),
    (IDENT,{'rain_differential':capture(0x31,123)}),
    (IDENT,{}),
    (IDENT,{'air_temperature':CapturedRead(ReadContext(7,4,0x1f,1),b'\x07\x04\x02\x00\x01\x00\x00')}),
])
def test_unqualified_identity_or_context_rejected(identity,samples):
    with pytest.raises(ValueError):decode_fixture(identity=identity,samples=samples)
