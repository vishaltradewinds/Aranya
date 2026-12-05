import pytest
from hashlib import sha256
from app.vedirect_battery_profile import decode_fixture,PROFILE

FIELDS=[('PID','0xA389'),('FW','fixture-v1'),('SER#','FIXTURE-02'),
    ('V','12600'),('I','-2000'),('P','-25'),('CE','-12000'),
    ('SOC','750'),('TTG','180'),('Alarm','OFF'),('AR','0')]

def block(fields):
    data=b''.join(b'\r\n'+k.encode()+b'\t'+v.encode() for k,v in fields)+b'\r\nChecksum\t'
    return data+bytes([-sum(data)%256])

def decode(fields=FIELDS,**kwargs):
    return decode_fixture(**{**dict(frame=block(fields),expected_firmware='fixture-v1',
        expected_serial='FIXTURE-02'),**kwargs})

def changed(key,value):
    return [(k,value if k==key else v) for k,v in FIELDS]

def test_scaled_monitor_estimates_and_provenance():
    result=decode()
    assert result['profile']==PROFILE
    assert [x['value'] for x in result['items']]==[12.6,-2.0,-25.0,-12.0,75.0,180.0]
    assert result['response_sha256']==sha256(block(FIELDS)).hexdigest()
    assert not result['review_required']
    assert result['reported_alarm_active'] is False
    for flag in ('device_identity_verified','exact_firmware_verified','checksum_authenticated',
            'measurement_freshness_verified','monitor_configuration_verified','battery_state_of_charge_verified',
            'battery_state_of_health_verified','autonomy_verified','power_continuity_verified',
            'physical_acceptance_verified','physical_activation_authorized'):
        assert result[flag] is False

@pytest.mark.parametrize('key,index',[('CE',3),('SOC',4),('TTG',5)])
def test_unsynchronised_or_dc_mode(key,index):
    result=decode(changed(key,'---'))
    assert result['items'][index]['value'] is None
    assert result['items'][index]['status']=='UNAVAILABLE_UNSYNCHRONISED_OR_DC_MODE'
    assert result['review_required']

def test_not_discharging_is_not_infinite_verified_autonomy():
    result=decode(changed('TTG','-1'))
    assert result['items'][5]['value'] is None
    assert result['items'][5]['status']=='DEVICE_REPORTS_NOT_DISCHARGING'
    assert not result['autonomy_verified']

def test_combined_alarm_mask_and_unknown_bits():
    result=decode(changed('AR',str(1+4+256)))
    assert result['reported_alarm_reasons']==['LOW_VOLTAGE','LOW_SOC']
    assert result['unknown_alarm_bits']==256 and result['review_required']

@pytest.mark.parametrize('key',['SOC','V','Alarm','AR'])
def test_missing_not_zero(key):
    result=decode([(k,v) for k,v in FIELDS if k!=key])
    assert result['review_required']
    if key=='Alarm':assert result['reported_alarm_active'] is None
    if key=='AR':assert result['reported_alarm_reason_mask'] is None

@pytest.mark.parametrize('key,value',[('PID','0xA056'),('FW','wrong'),('SER#','wrong'),
    ('SOC','1001'),('SOC','-1'),('TTG','-2'),('V','---'),('I','NaN'),('Alarm','UNKNOWN'),('AR','-1')])
def test_bad_identity_or_value(key,value):
    with pytest.raises(ValueError):decode(changed(key,value))

def test_shared_checksum_guard():
    frame=block(FIELDS)
    with pytest.raises(ValueError):decode(frame=frame[:-1]+bytes([frame[-1]^1]))
