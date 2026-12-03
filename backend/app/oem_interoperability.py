"""Single closed registry for offline OEM fixture interoperability.

No dynamic imports, URLs, network I/O, live equipment authorization, or
promotion of fixture evidence into operational measurements.
"""
from dataclasses import dataclass
from hashlib import sha256
from types import MappingProxyType
from typing import Callable
import json
from . import wxt536_profile as weather
from . import onvif_camera_profile as camera
from . import sps30_profile as particulate
from . import vedirect_solar_profile as solar
from . import vedirect_battery_profile as battery

CONTRACT='ARANYA-ASU-OEM-INTEROPERABILITY/1'

@dataclass(frozen=True)
class Profile:
    function:str
    manufacturer:str
    model:str
    interface:str
    source:str
    revision:str
    decode:Callable
    component_only:bool=False

PROFILES=MappingProxyType({
    camera.PROFILE:Profile('EQ01','Axis','AXIS Q1952-E','ONVIF_MEDIA1',
        'https://help.axis.com/en-us/axis-q1952-e','UNVERSIONED_REFERENCE',camera.decode_fixture),
    weather.PROFILE:Profile('EQ02','Vaisala','WXT536','MODBUS_RTU',weather.SOURCE,'M211840EN-G',weather.decode_fixture),
    particulate.PROFILE:Profile('EQ03','Sensirion','SPS30','I2C_FLOAT',particulate.SOURCE,'2.0-D1-2023-06',particulate.decode_fixture,True),
    solar.PROFILE:Profile('EQ09','Victron','SmartSolar MPPT 100/30','VE_DIRECT_TEXT',solar.SOURCE,'3.34',solar.decode_fixture),
    battery.PROFILE:Profile('EQ11','Victron','SmartShunt 500A/50mV','VE_DIRECT_TEXT',battery.SOURCE,'3.34',battery.decode_fixture),
})

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)

def digest(value):
    return sha256(canonical(value).encode('ascii')).hexdigest()

def catalog():
    return {'contract':CONTRACT,'profiles':[
        dict(profile=key,equipment_function=p.function,manufacturer=p.manufacturer,
             model=p.model,interface=p.interface,source=p.source,source_revision=p.revision,
             component_only=p.component_only,evidence_basis='OFFLINE_SYNTHETIC_ONLY',
             physical_acceptance_verified=False)
        for key,p in PROFILES.items()], 'physical_activation_authorized':False}

def evaluate_fixture(profile, *, equipment_function, arguments):
    if type(profile) is not str or profile not in PROFILES:
        raise ValueError('Unknown offline interoperability profile')
    p=PROFILES[profile]
    if equipment_function!=p.function or type(arguments) is not dict:
        raise ValueError('Profile function mismatch or invalid arguments')
    try:
        result=p.decode(**arguments)
    except (ValueError,TypeError,OverflowError):
        raise ValueError('Invalid offline OEM fixture') from None
    if (result.get('profile')!=profile or result.get('equipment_function',p.function)!=p.function
            or result.get('evidence_basis')!='SYNTHETIC_RESPONSE'
            or result.get('physical_acceptance_verified') is not False
            or result.get('physical_activation_authorized') is not False):
        raise ValueError('Unexpected decoder evidence boundary')
    review=(result.get('review_required',False) or bool(result.get('missing_quantities'))
            or result.get('status') in ('NO_NEW_SAMPLE','REVIEW_REQUIRED')
            or any(x.get('status') not in ('DECODED_SYNTHETIC','DEVICE_REPORTS_NOT_DISCHARGING')
                for x in result.get('items',[])))
    # Keep complete decoder evidence intact, including raw bytes where the
    # decoder retains them. Camera evidence intentionally includes digests only.
    return dict(contract=CONTRACT,profile=profile,equipment_function=p.function,
        result=result,result_sha256=digest(result),component_only=p.component_only,
        diagnostic_status='REVIEW_REQUIRED' if review else 'FIXTURE_DECODED',
        operational_health_verified=False,scientific_use_authorized=False,
        physical_acceptance_verified=False,physical_activation_authorized=False)

def evaluate_set(entries):
    """Bounded in-memory fixture batch. No timestamps or physical site claims.

    Each function occurs at most once in this first acceptance contract.
    Missing equipment functions are not considered healthy or absent.
    """
    if type(entries) is not list or not 1<=len(entries)<=len(PROFILES):
        raise ValueError('Bounded fixture set required')
    results={}
    for item in entries:
        if type(item) is not dict or set(item)!={'profile','equipment_function','arguments'}:
            raise ValueError('Invalid fixture entry')
        function=item['equipment_function']
        if type(function) is not str or function in results:
            raise ValueError('Duplicate or invalid equipment function')
        results[function]=evaluate_fixture(**item)
    expected=sorted(p.function for p in PROFILES.values())
    missing=[f for f in expected if f not in results]
    ordered=[results[f] for f in sorted(results)]
    body=dict(contract=CONTRACT,results=ordered,expected_profile_functions=expected,
        missing_profile_functions=missing,review_required=bool(missing or any(
            x['diagnostic_status']=='REVIEW_REQUIRED' for x in ordered)),
        operational_health_verified=False,power_continuity_verified=False,
        wildfire_detection_verified=False,scientific_use_authorized=False,
        physical_acceptance_verified=False,physical_activation_authorized=False)
    return {**body,'manifest_sha256':digest(body)}
