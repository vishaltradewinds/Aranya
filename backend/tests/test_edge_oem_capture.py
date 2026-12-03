from copy import deepcopy
from hashlib import sha256
import pytest
from app import oem_interoperability as registry
from app.edge_oem_capture import capture,verify_capture,MAX_BYTES
from app import onvif_camera_profile as camera
from app import wxt536_profile as weather

SCOPE=dict(organization_id='synthetic-org',unit_id='synthetic-beat',set_id='asu-01')

def inputs():
    return {**SCOPE,'run':'fixture-run','sequence':1,'profiles':list(registry.PROFILES)}

def test_full_capture_exact_replay_and_raw_camera_bytes():
    value=capture(**inputs())
    assert value==verify_capture(value,**SCOPE)
    assert value==capture(**{**inputs(),'profiles':list(reversed(inputs()['profiles']))})
    assert len(registry.canonical(value))<=MAX_BYTES
    assert value['physical_units_tested']==0
    for flag in ('device_identity_verified','authenticated_capture','operational_ingestion_authorized',
                 'scientific_use_authorized','physical_activation_authorized'):
        assert value[flag] is False
    assert value['manifest']['missing_profile_functions']==[]
    rows={x['profile']:x for x in value['raw_responses']}
    raw=rows[camera.PROFILE]['arguments']['device_info']
    assert b'GetDeviceInformationResponse' in bytes.fromhex(raw['hex'])
    assert raw['sha256']==sha256(bytes.fromhex(raw['hex'])).hexdigest()
    result=next(x for x in value['manifest']['results'] if x['profile']==camera.PROFILE)
    assert result['result']['response_sha256']['device_information']==raw['sha256']
    source=rows[weather.PROFILE]['arguments']['samples']['air_temperature']
    assert source['context']==dict(unit=7,function=4,address=31,count=1)
    assert source['response']['sha256']==sha256(bytes.fromhex(source['response']['hex'])).hexdigest()

@pytest.mark.parametrize('field,value',[
    ('sequence',True),('sequence',0),('sequence',10001),
    ('run','../outside'),('unit_id',''),('profiles',[]),
    ('profiles',[camera.PROFILE,camera.PROFILE]),('profiles',['UNKNOWN/1']),
])
def test_invalid_capture_rejected(field,value):
    with pytest.raises(ValueError):capture(**{**inputs(),field:value})

def test_partial_capture_remains_review_required():
    result=capture(**{**inputs(),'profiles':[camera.PROFILE]})
    assert result['manifest']['missing_profile_functions']==['EQ02','EQ03','EQ09','EQ11']
    assert result['manifest']['review_required'] is True

@pytest.mark.parametrize('mutation',['raw','manifest','scope','authority','extra','size'])
def test_recomputed_outer_digest_does_not_bypass_replay(mutation):
    value=deepcopy(capture(**inputs()))
    if mutation=='raw':
        row=next(x for x in value['raw_responses'] if x['profile']==camera.PROFILE)
        raw=row['arguments']['device_info']
        raw['hex']='00';raw['sha256']=sha256(b'\x00').hexdigest()
    elif mutation=='manifest':value['manifest']['review_required']=True
    elif mutation=='scope':value['scope']['unit_id']='different-beat'
    elif mutation=='authority':value['operational_ingestion_authorized']=True
    elif mutation=='extra':value['arbitrary_input']='untrusted'
    else:value['extra']='x'*MAX_BYTES
    value['capture_sha256']=registry.digest({k:v for k,v in value.items() if k!='capture_sha256'})
    with pytest.raises(ValueError):verify_capture(value,**SCOPE)

def test_scope_bound_capture_digest():
    a=capture(**inputs())
    b=capture(**{**inputs(),'sequence':2})
    assert a['capture_sha256']!=b['capture_sha256']
    with pytest.raises(ValueError):verify_capture(a,**{**SCOPE,'set_id':'other-set'})
