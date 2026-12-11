import pytest
from hashlib import sha256
from app.vedirect_solar_profile import decode_fixture,parse_block,PROFILE

FIELDS=[('PID','0xA056'),('FW','fixture-v1'),('SER#','FIXTURE-01'),
        ('V','12600'),('I','-125'),('VPV','32100'),('PPV','120'),('CS','3'),('ERR','0')]

def block(fields):
    content=b''.join(b'\r\n'+k.encode('ascii')+b'\t'+v.encode('ascii') for k,v in fields)+b'\r\nChecksum\t'
    return content+bytes([-sum(content)%256])

def decode(fields=FIELDS,**kwargs):
    return decode_fixture(**{**dict(frame=block(fields),expected_firmware='fixture-v1',expected_serial='FIXTURE-01'),**kwargs})

def test_scaled_measurements_and_identity():
    result=decode()
    assert result['profile']==PROFILE
    assert [x['value'] for x in result['items']]==[12.6,-0.125,32.1,120.0]
    assert result['charge_state']=='BULK' and not result['review_required']
    assert result['response_sha256']==sha256(block(FIELDS)).hexdigest()
    assert result['response_hex']==block(FIELDS).hex()
    for name in ('checksum_authenticated','device_identity_verified','exact_firmware_verified',
        'battery_state_of_charge_verified','battery_state_of_health_verified','power_continuity_verified',
        'physical_acceptance_verified','physical_activation_authorized'):
        assert result[name] is False

def test_missing_and_fault_never_healthy():
    result=decode([(k,v) for k,v in FIELDS if k not in ('VPV','ERR')])
    assert result['missing_quantities']==['panel_voltage']
    assert result['reported_error_code'] is None and result['review_required']
    assert result['items'][2]['value'] is None

@pytest.mark.parametrize('key,value',[('CS','2'),('CS','255'),('ERR','17'),('ERR','119')])
def test_reported_status_requires_review(key,value):
    assert decode([(k,value if k==key else v) for k,v in FIELDS])['review_required']

@pytest.mark.parametrize('key,value',[('PID','0xA057'),('FW','fixture-v2'),('SER#','FIXTURE-02'),
    ('V','-1'),('PPV','-1'),('I','1.5'),('VPV','NaN'),('ERR','256')])
def test_invalid_values(key,value):
    with pytest.raises(ValueError):decode([(k,value if k==key else v) for k,v in FIELDS])

@pytest.mark.parametrize('extra',[('v','12'),('Checksum','a'),('FW','fixture-v1'),
    ('X','a:b'),('X','a\tb')])
def test_invalid_field_structure(extra):
    with pytest.raises(ValueError):decode(FIELDS+[extra])

@pytest.mark.parametrize('frame',[block(FIELDS)[:-1],block(FIELDS)+b'\r\n',block(FIELDS)*2,
    block(FIELDS)[:-1]+bytes([block(FIELDS)[-1]^1]),b'x'*2049])
def test_invalid_frame(frame):
    with pytest.raises(ValueError):decode(frame=frame)

def test_binary_checksum_can_equal_newline_or_control_byte():
    for target in (0,9,10,13,255):
        frame=next(block([('X',chr(a)+chr(b)+chr(c))])
                   for a in range(32,127) for b in range(32,127) for c in range(32,127)
                   if 58 not in (a,b,c) and block([('X',chr(a)+chr(b)+chr(c))])[-1]==target)
        assert parse_block(frame)['X']
