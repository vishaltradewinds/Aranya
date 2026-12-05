import pytest
from hashlib import sha256
from app.onvif_camera_profile import decode_fixture,SOAP,DEV,MEDIA,TT


def soap(content):
    return (f'<s:Envelope xmlns:s="{SOAP}" xmlns:d="{DEV}" xmlns:m="{MEDIA}" xmlns:t="{TT}">'
            f'<s:Body>{content}</s:Body></s:Envelope>').encode()


DEVICE=soap('<d:GetDeviceInformationResponse><d:Manufacturer>AXIS</d:Manufacturer>'
    '<d:Model>AXIS Q1952-E</d:Model><d:FirmwareVersion>fixture-v1</d:FirmwareVersion>'
    '</d:GetDeviceInformationResponse>')
PROFILES=soap('<m:GetProfilesResponse><m:Profiles token="fixture-stream">'
    '<t:VideoEncoderConfiguration><t:Encoding>H264</t:Encoding>'
    '<t:Resolution><t:Width>640</t:Width><t:Height>480</t:Height></t:Resolution>'
    '</t:VideoEncoderConfiguration></m:Profiles></m:GetProfilesResponse>')
URI=soap('<m:GetStreamUriResponse><m:MediaUri><t:Uri>rtsp://camera.invalid:554/fixture'
    '</t:Uri></m:MediaUri></m:GetStreamUriResponse>')


def inputs():
    return dict(device_info=DEVICE,profiles=PROFILES,stream_uri=URI,
        expected_firmware='fixture-v1',selected_token='fixture-stream')


def test_fixture_profile_no_live_authority():
    result=decode_fixture(**inputs())
    assert (result['codec'],result['width'],result['height'])==('H264',640,480)
    assert result['response_sha256']['device_information']==sha256(DEVICE).hexdigest()
    assert result['response_sha256']['profiles']==sha256(PROFILES).hexdigest()
    assert result['response_sha256']['stream_uri']==sha256(URI).hexdigest()
    assert 'rtsp://' not in str(result)
    for key in ('stream_uri_returned','stream_request_binding_verified','live_stream_verified',
        'exact_firmware_verified','physical_acceptance_verified','fire_detection_verified','physical_activation_authorized'):
        assert result[key] is False


@pytest.mark.parametrize('key,value',[
    ('device_info',DEVICE.replace(b'AXIS Q1952-E',b'wrong')),
    ('expected_firmware','fixture-v2'),
    ('selected_token','missing'),
    ('profiles',PROFILES.replace(b'H264',b'UNKNOWN')),
    ('profiles',PROFILES.replace(b'<t:Width>640',b'<t:Width>0')),
    ('profiles',PROFILES.replace(b'</m:GetProfilesResponse>',b'<m:Profiles token="fixture-stream"/></m:GetProfilesResponse>')),
    ('device_info',b'<!DOCTYPE a [<!ENTITY x SYSTEM "file:///nonexistent">]>'+DEVICE),
    ('device_info',b'<?xml version="1.0"?>'+DEVICE),
    ('device_info',DEVICE.replace(b'<d:Manufacturer>',b'<d:Manufacturer>AXIS</d:Manufacturer><d:Manufacturer>')),
    ('device_info',b'x'*65537),
    ('stream_uri',URI.replace(b'camera.invalid',b'other.invalid')),
    ('stream_uri',URI.replace(b'camera.invalid',b'user:secret@camera.invalid')),
    ('stream_uri',URI.replace(b'/fixture',b'/../fixture')),
    ('stream_uri',URI.replace(b'/fixture',b'/fixture?token=secret')),
    ('stream_uri',URI.replace(b'rtsp://',b'http://')),
    ('stream_uri',URI.replace(b'GetStreamUriResponse',b'Fault')),
])
def test_bad_fixture_rejected(key,value):
    with pytest.raises(ValueError):decode_fixture(**{**inputs(),key:value})
