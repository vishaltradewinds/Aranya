import pytest
from app import oem_interoperability as registry
from app import wxt536_profile as weather, onvif_camera_profile as camera
from app import sps30_profile as particulate, vedirect_solar_profile as solar
from app import vedirect_battery_profile as battery
from test_wxt536_profile import capture,IDENT
from test_onvif_camera_profile import inputs as camera_inputs
from test_sps30_profile import inputs as pm_inputs,WAIT
from test_vedirect_solar_profile import block as solar_block,FIELDS as SOLAR_FIELDS
from test_vedirect_battery_profile import block as battery_block,FIELDS as BATTERY_FIELDS


def entries():
    return [
        dict(profile=camera.PROFILE,equipment_function='EQ01',arguments=camera_inputs()),
        dict(profile=weather.PROFILE,equipment_function='EQ02',arguments=dict(identity=IDENT,
            samples={name:capture(row[0],max(0,row[3])) for name,row in weather.REGISTERS.items()})),
        dict(profile=particulate.PROFILE,equipment_function='EQ03',arguments=pm_inputs()),
        dict(profile=solar.PROFILE,equipment_function='EQ09',arguments=dict(frame=solar_block(SOLAR_FIELDS),
            expected_firmware='fixture-v1',expected_serial='FIXTURE-01')),
        dict(profile=battery.PROFILE,equipment_function='EQ11',arguments=dict(frame=battery_block(BATTERY_FIELDS),
            expected_firmware='fixture-v1',expected_serial='FIXTURE-02')),
    ]


def test_closed_catalog_and_complete_manifest():
    result=registry.evaluate_set(entries())
    assert result['expected_profile_functions']==['EQ01','EQ02','EQ03','EQ09','EQ11']
    assert result['missing_profile_functions']==[] and result['review_required'] is False
    assert len(registry.catalog()['profiles'])==5
    assert result==registry.evaluate_set(list(reversed(entries())))
    assert result['manifest_sha256']==registry.digest({k:v for k,v in result.items() if k!='manifest_sha256'})
    for item in result['results']:
        assert item['result_sha256']==registry.digest(item['result'])
        assert item['operational_health_verified'] is False
    assert result['results'][2]['component_only'] is True
    for key in ('operational_health_verified','power_continuity_verified','wildfire_detection_verified',
                'scientific_use_authorized','physical_acceptance_verified','physical_activation_authorized'):
        assert result[key] is False


def test_missing_is_not_healthy():
    result=registry.evaluate_set([entries()[0]])
    assert result['missing_profile_functions']==['EQ02','EQ03','EQ09','EQ11']
    assert result['review_required']


def test_no_sample_requires_review():
    data=entries()
    data[2]['arguments'].update(ready_response=WAIT,measurement_response=None)
    result=registry.evaluate_set(data)
    assert result['review_required'] and result['results'][2]['diagnostic_status']=='REVIEW_REQUIRED'


def test_bad_weather_value_requires_review():
    data=entries()
    data[1]['arguments']['samples']['air_temperature']=capture(0x1f,32767)
    result=registry.evaluate_set(data)
    assert result['review_required'] and result['results'][1]['diagnostic_status']=='REVIEW_REQUIRED'


@pytest.mark.parametrize('mutation',['unknown','wrong_function','duplicate','extra','bad_args','empty','too_many','bad_shape'])
def test_fail_closed(mutation):
    data=entries()
    if mutation=='unknown':data[0]['profile']='UNTRUSTED/1'
    elif mutation=='wrong_function':data[0]['equipment_function']='EQ02'
    elif mutation=='duplicate':data=[data[0],data[0]]
    elif mutation=='extra':data[0]['physical_activation_authorized']=True
    elif mutation=='bad_args':data[0]['arguments']={}
    elif mutation=='empty':data=[]
    elif mutation=='too_many':data.append(data[0])
    else:data=[None]
    with pytest.raises(ValueError):registry.evaluate_set(data)


def test_registry_is_immutable():
    with pytest.raises(TypeError):registry.PROFILES['UNKNOWN']=None


@pytest.mark.parametrize('field,value,remove',[
    ('equipment_function',None,True),('equipment_function','EQ03',False),
    ('physical_acceptance_verified',None,True),('physical_acceptance_verified',True,False),
    ('physical_activation_authorized',True,False),
])
def test_decoder_boundary_is_explicit(monkeypatch,field,value,remove):
    from dataclasses import replace
    from types import MappingProxyType
    original=registry.PROFILES[camera.PROFILE]
    def altered(**kwargs):
        result=original.decode(**kwargs)
        if remove:result.pop(field,None)
        else:result[field]=value
        return result
    monkeypatch.setattr(registry,'PROFILES',MappingProxyType({
        **registry.PROFILES,camera.PROFILE:replace(original,decode=altered)}))
    with pytest.raises(ValueError,match='Unexpected decoder evidence boundary'):
        registry.evaluate_fixture(**entries()[0])
