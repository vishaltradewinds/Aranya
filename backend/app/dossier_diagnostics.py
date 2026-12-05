"""Versioned server-generated OEM fixture suite bound to a dossier.

These fixed protocol examples exercise software only. They are not captures
from the declared candidate, its firmware, or the proposed physical site.
"""
from struct import pack
from . import oem_interoperability as registry
from . import wxt536_profile as weather, onvif_camera_profile as camera
from . import sps30_profile as pm, vedirect_solar_profile as solar
from . import vedirect_battery_profile as battery
from .modbus_read_adapter import ReadContext,crc16

CONTRACT='ARANYA-ASU-DOSSIER-DIAGNOSTICS/1'
SUITE='BUILTIN-SYNTHETIC-RESPONSES/1'

def _rtu(address,value):
    raw=pack('>BBBH',7,4,2,value)
    return weather.CapturedRead(ReadContext(7,4,address,1),raw+crc16(raw).to_bytes(2,'little'))

def _soap(body):
    return (f'<s:Envelope xmlns:s="{camera.SOAP}" xmlns:d="{camera.DEV}" xmlns:m="{camera.MEDIA}" xmlns:t="{camera.TT}">'
        f'<s:Body>{body}</s:Body></s:Envelope>').encode('ascii')

def _protected(raw):
    return b''.join(raw[i:i+2]+bytes([pm.crc8(raw[i:i+2])]) for i in range(0,len(raw),2))

def _block(fields):
    raw=b''.join(b'\r\n'+k.encode('ascii')+b'\t'+v.encode('ascii') for k,v in fields)+b'\r\nChecksum\t'
    return raw+bytes([-sum(raw)%256])

def fixture_arguments(profile):
    if profile==camera.PROFILE:
        return dict(device_info=_soap('<d:GetDeviceInformationResponse><d:Manufacturer>AXIS</d:Manufacturer>'
            '<d:Model>AXIS Q1952-E</d:Model><d:FirmwareVersion>fixture-v1</d:FirmwareVersion></d:GetDeviceInformationResponse>'),
            profiles=_soap('<m:GetProfilesResponse><m:Profiles token="fixture-stream"><t:VideoEncoderConfiguration>'
            '<t:Encoding>H264</t:Encoding><t:Resolution><t:Width>640</t:Width><t:Height>480</t:Height>'
            '</t:Resolution></t:VideoEncoderConfiguration></m:Profiles></m:GetProfilesResponse>'),
            stream_uri=_soap('<m:GetStreamUriResponse><m:MediaUri><t:Uri>rtsp://camera.invalid:554/fixture'
            '</t:Uri></m:MediaUri></m:GetStreamUriResponse>'),
            expected_firmware='fixture-v1',selected_token='fixture-stream')
    if profile==weather.PROFILE:
        values=(450,240,25,900,10132,1234,98)
        return dict(identity=_rtu(0,0x0612),samples={name:_rtu(row[0],value)
            for (name,row),value in zip(weather.REGISTERS.items(),values)})
    if profile==pm.PROFILE:
        return dict(address=0x69,ready_pointer=0x0202,measurement_pointer=0x0300,output_format=3,
            ready_response=_protected(b'\x00\x01'),measurement_response=_protected(
                pack('>10f',1.25,2.5,4.,10.,50.,60.,70.,80.,90.,0.5)))
    if profile==solar.PROFILE:
        fields=[('PID','0xA056'),('FW','fixture-v1'),('SER#','FIXTURE-01'),('V','12600'),
            ('I','-125'),('VPV','32100'),('PPV','120'),('CS','3'),('ERR','0')]
        return dict(frame=_block(fields),expected_firmware='fixture-v1',expected_serial='FIXTURE-01')
    if profile==battery.PROFILE:
        fields=[('PID','0xA389'),('FW','fixture-v1'),('SER#','FIXTURE-02'),('V','12600'),
            ('I','-2000'),('P','-25'),('CE','-12000'),('SOC','750'),('TTG','180'),('Alarm','OFF'),('AR','0')]
        return dict(frame=_block(fields),expected_firmware='fixture-v1',expected_serial='FIXTURE-02')
    raise ValueError('Unsupported fixture profile')

def diagnostic_snapshot(design,qualification,qualification_record,selected):
    """Select exact declared candidates, never arbitrary input bytes/outputs."""
    if design.input_basis!='SYNTHETIC_SCENARIO' or qualification.basis!='SYNTHETIC_SCENARIO':
        raise ValueError('Synthetic design and declarations required')
    if type(selected) is not list or not 1<=len(selected)<=5 or any(type(i) is not int or not 0<=i<len(qualification.candidates) for i in selected):
        raise ValueError('Invalid candidate selection')
    if len(set(selected))!=len(selected):
        raise ValueError('Duplicate selection')
    links=[];entries=[]
    for index in sorted(selected):
        c=qualification.candidates[index]
        p=registry.PROFILES.get(c.interface_profile)
        if p is None or (c.function,c.manufacturer.casefold(),c.model.casefold())!=(p.function,p.manufacturer.casefold(),p.model.casefold()):
            raise ValueError('Candidate does not match documented offline profile')
        links.append(dict(candidate_index=index,candidate_sha256=registry.digest(c.model_dump(mode='json')),
            profile=c.interface_profile,equipment_function=c.function,declared_candidate_quantity=c.quantity,
            physical_units_tested=0,declared_firmware_verified=False))
        entries.append(dict(profile=c.interface_profile,equipment_function=c.function,arguments=fixture_arguments(c.interface_profile)))
    manifest=registry.evaluate_set(entries)
    body=dict(contract=CONTRACT,fixture_suite=SUITE,selected_candidate_indices=sorted(selected),
        qualification_sha256=qualification_record['declaration_sha256'],
        engineering_input_sha256=qualification_record['engineering_input_sha256'],
        candidate_links=links,manifest=manifest,evidence_basis='SERVER_GENERATED_SYNTHETIC_RESPONSES',
        qualification_status='HOLD_UNVERIFIED',physical_units_tested=0,actual_candidate_capture=False,
        procurement_authorized_inr=0,physical_acceptance_verified=False,physical_activation_authorized=False)
    return {**body,'diagnostics_sha256':registry.digest(body)}
