from hashlib import sha256
import pytest
from app.fsi_adapter import HEADER,FORMAT,GRID,parse_fixture,compare_fixture


def fixture(*rows):
    return (','.join(HEADER)+'\n'+'\n'.join(','.join(row) for row in rows)+'\n').encode()


def row(ref='SYN-a',sensor='VIIRS',time='2026-01-01T00:00:00+00:00',x='25',y='60',sim='true'):
    return (FORMAT,GRID,ref,sensor,time,x,y,sim)


def snapshot():
    return dict(grid=GRID,simulated=True,operational_incident=False,physical_activation_authorized=False,
                position_at_event_verified=False,current_set_position=dict(x=25,y=60),evidence=[
                    dict(observed_at='2026-01-01T00:01:00+00:00',payload_sha256='a'*64,credential_active=True,
                         observation=dict(observation_id='obs-a',review_status='PENDING_INDEPENDENT_REVIEW')),
                    dict(observed_at='2026-01-01T00:01:00+00:00',payload_sha256='b'*64,credential_active=True,observation=None)])


def test_parser_provenance():
    raw=fixture(row(),row('SYN-b',sensor='MODIS'))
    batch=parse_fixture(raw)
    assert batch.sha256==sha256(raw).hexdigest()
    assert [a.sensor for a in batch.alerts]==['VIIRS','MODIS']


@pytest.mark.parametrize('raw',[b'',b'x'*65537,b'wrong\n',fixture(),fixture(row(sim='false')),fixture(row(sensor='OTHER')),
    fixture(row(ref='official-1')),fixture(row(time='2026-01-01T00:00:00')),fixture(row(x='-1')),fixture(row(y='1000001')),
    fixture(row(),row()),fixture(*(row('SYN-'+str(i)) for i in range(101))),b'\xff'])
def test_invalid_fixture(raw):
    with pytest.raises(ValueError):parse_fixture(raw)


def test_candidate_is_not_fire_confirmation():
    report=compare_fixture(fixture(row(),row('SYN-far',x='100'),row('SYN-late',time='2026-01-02T00:00:00Z')),snapshot(),radius=0,window_seconds=60)
    assert len(report['candidates'])==1 and report['candidates'][0]['links'][0]['observation_id']=='obs-a'
    assert len(report['candidates'][0]['links'])==1
    assert report['confidence'] is None
    assert not any(report[k] for k in ('official_source_verified','position_at_event_verified','operational_incident','physical_activation_authorized','feedback_sent'))


@pytest.mark.parametrize('key,value',[('simulated',False),('operational_incident',True),('physical_activation_authorized',True),('position_at_event_verified',True),('grid','WGS84')])
def test_untrusted_projection_denied(key,value):
    s=snapshot();s[key]=value
    with pytest.raises(ValueError):compare_fixture(fixture(row()),s,radius=1,window_seconds=60)


def test_no_match_not_safe():
    report=compare_fixture(fixture(row()),snapshot(),radius=0,window_seconds=59)
    assert report['candidates']==[] and report['confidence'] is None


@pytest.mark.parametrize('radius,window',[(-1,60),(True,60),(1,-1),(1,86401)])
def test_limits(radius,window):
    with pytest.raises(ValueError):compare_fixture(fixture(row()),snapshot(),radius=radius,window_seconds=window)
