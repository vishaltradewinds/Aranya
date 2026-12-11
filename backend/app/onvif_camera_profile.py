"""Offline ONVIF Media 1 qualification for a synthetic Axis Q1952-E fixture.

Only parses caller-supplied responses; never discovers, contacts, streams,
authenticates to or configures a camera. Not a conformance test.
"""
from hashlib import sha256
from xml.etree import ElementTree as ET
from urllib.parse import urlsplit
import re

PROFILE='AXIS-Q1952-E-ONVIF-MEDIA1-FIXTURE/1'
SOAP='http://www.w3.org/2003/05/soap-envelope'
DEV='http://www.onvif.org/ver10/device/wsdl'
MEDIA='http://www.onvif.org/ver10/media/wsdl'
TT='http://www.onvif.org/ver10/schema'
FIXTURE_HOST='camera.invalid'

def tag(ns,name):
    return '{'+ns+'}'+name

def response(data,namespace,operation):
    if type(data) is not bytes or not 1<=len(data)<=65536:
        raise ValueError('Bounded XML response required')
    # Narrow UTF-8 fixture subset: no DTD, entities, XML declarations,
    # processing instructions or comments. Do not parse arbitrary XML.
    try:
        raw=data.decode('utf-8')
        if '\x00' in raw or '<!' in raw or '<?' in raw:
            raise ValueError('Unsupported XML construct')
        root=ET.fromstring(raw)
    except (UnicodeError,ET.ParseError):
        raise ValueError('Invalid fixture XML') from None
    if sum(1 for _ in root.iter())>512 or root.tag!=tag(SOAP,'Envelope'):
        raise ValueError('Unexpected SOAP envelope')
    body=root.findall(tag(SOAP,'Body'))
    if len(body)!=1 or len(body[0])!=1 or body[0][0].tag!=tag(namespace,operation):
        raise ValueError('Unexpected SOAP response')
    return body[0][0]

def one(parent,ns,name):
    children=parent.findall(tag(ns,name))
    if len(children)!=1:
        raise ValueError('Missing or duplicate response field')
    return children[0]

def field(parent,ns,name,limit=120):
    element=one(parent,ns,name)
    value=element.text
    if len(element) or not value or len(value)>limit or value.strip()!=value or not value.isprintable():
        raise ValueError('Invalid response field')
    return value

def integer(parent,ns,name,maximum):
    value=field(parent,ns,name,8)
    if not re.fullmatch(r'[0-9]+',value) or not 1<=int(value)<=maximum:
        raise ValueError('Invalid encoder configuration')
    return int(value)

def decode_fixture(*,device_info,profiles,stream_uri,expected_firmware,selected_token):
    if (type(expected_firmware) is not str or not re.fullmatch(r'[A-Za-z0-9._-]{1,80}',expected_firmware)
            or type(selected_token) is not str or not re.fullmatch(r'[A-Za-z0-9._-]{1,80}',selected_token)):
        raise ValueError('Explicit fixture firmware and profile required')
    device=response(device_info,DEV,'GetDeviceInformationResponse')
    if (field(device,DEV,'Manufacturer')!='AXIS' or field(device,DEV,'Model')!='AXIS Q1952-E'
            or field(device,DEV,'FirmwareVersion')!=expected_firmware):
        raise ValueError('Fixture device identity mismatch')
    collection=response(profiles,MEDIA,'GetProfilesResponse')
    rows=collection.findall(tag(MEDIA,'Profiles'))
    tokens=[row.get('token') for row in rows]
    if not 1<=len(rows)<=32 or any(not t or not re.fullmatch(r'[A-Za-z0-9._-]{1,80}',t) for t in tokens) or len(tokens)!=len(set(tokens)):
        raise ValueError('Invalid media profile collection')
    if selected_token not in tokens:
        raise ValueError('Selected profile not reported')
    profile=rows[tokens.index(selected_token)]
    encoder=one(profile,TT,'VideoEncoderConfiguration')
    codec=field(encoder,TT,'Encoding')
    if codec not in ('JPEG','H264','MPEG4'):
        raise ValueError('Unsupported Media 1 encoding')
    resolution=one(encoder,TT,'Resolution')
    width=integer(resolution,TT,'Width',8192)
    height=integer(resolution,TT,'Height',8192)
    media=response(stream_uri,MEDIA,'GetStreamUriResponse')
    uri=field(one(media,MEDIA,'MediaUri'),TT,'Uri',512)
    try:
        if not re.fullmatch(r'rtsp://camera\.invalid(?::554)?/[A-Za-z0-9/_.-]+',uri):
            raise ValueError('Outside offline fixture URI scope')
        parsed=urlsplit(uri)
        if parsed.hostname!=FIXTURE_HOST or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError('Outside offline fixture URI scope')
        if any(part in ('.','..') for part in parsed.path.split('/')):
            raise ValueError('Invalid fixture stream path')
    except ValueError:
        raise ValueError('Outside offline fixture URI scope') from None
    return {'profile':PROFILE,'equipment_function':'EQ01','model':'AXIS Q1952-E',
        'declared_firmware':expected_firmware,'selected_profile':selected_token,
        'codec':codec,'width':width,'height':height,
        'response_sha256':{k:sha256(v).hexdigest() for k,v in
            [('device_information',device_info),('profiles',profiles),('stream_uri',stream_uri)]},
        'uri_scope':'RESERVED_SYNTHETIC_HOST','evidence_basis':'SYNTHETIC_RESPONSE',
        'stream_uri_returned':False,'stream_request_binding_verified':False,
        'live_stream_verified':False,'exact_firmware_verified':False,
        'physical_acceptance_verified':False,'fire_detection_verified':False,
        'physical_activation_authorized':False}
