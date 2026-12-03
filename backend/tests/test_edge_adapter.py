import json
import pytest
from sqlalchemy import text
from app.edge_adapter import FixtureSource, ScenarioSource, checked_frames, MAX_BYTES
from app.edge_outbox import Outbox
from app.mqtt_link import make_transport
from app.virtual_lab import scenario
from test_mqtt_link import link
from test_set_bound_telemetry import multi
from test_asu01_integration import system


def export(path, rows):
    path.write_text(json.dumps({'format':'ARANYA-SYNTHETIC-FRAMES/1','frames':rows}))
    return FixtureSource(path)


def rows(run='adapter'):
    return [f.model_dump(mode='json') for f in scenario(run)]


def test_fixture_to_mqtt_and_canonical_storage(tmp_path,link):
    engine,keys,bindings,calls,_,exchange=link
    source=export(tmp_path/'frames.json',rows()[2:])
    q=Outbox(tmp_path/'cache.sqlite',organization='org',unit='beat',actor='field',set_id='a')
    assert q.stage(run='adapter',keys=keys['a'],source=source)['pending']==3
    assert q.drain(make_transport(bindings,exchange))['delivered']==3
    assert [json.loads(bytes.fromhex(c[2]['payload_hex']))['frame'] for c in calls]==rows()[2:]
    with engine.connect() as db:
        assert db.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one()==8
        assert db.execute(text('SELECT count(*) FROM wildfire_observations')).scalar_one()==6


@pytest.mark.parametrize('mutation',['mixed','duplicate','reverse','live','missing-provenance','unknown-device','bad-signal','unknown-field','empty'])
def test_reject_bad_fixture(tmp_path,mutation):
    data=rows()
    if mutation=='mixed':data[1]['run']='other'
    elif mutation=='duplicate':data[1]['sequence']=data[0]['sequence']
    elif mutation=='reverse':data.reverse()
    elif mutation=='live':data[0]['simulated']=False
    elif mutation=='missing-provenance':del data[0]['simulated']
    elif mutation=='unknown-device':data[0]['device']='unknown'
    elif mutation=='bad-signal':data[2]['signal']='HEAT'
    elif mutation=='unknown-field':data[0]['physical_value']=123
    elif mutation=='empty':data=[]
    with pytest.raises(ValueError):export(tmp_path/'frames.json',data).read('adapter')


def test_bound_and_schema(tmp_path):
    path=tmp_path/'frames.json';path.write_bytes(b'x'*(MAX_BYTES+1))
    with pytest.raises(ValueError):FixtureSource(path).read('adapter')
    path.write_text('{}')
    with pytest.raises(ValueError):FixtureSource(path).read('adapter')
    with pytest.raises(ValueError):checked_frames('adapter',iter(scenario('adapter')))
    assert ScenarioSource().read('adapter')==scenario('adapter')


def test_invalid_adapter_stages_nothing(tmp_path,link):
    _,keys,_,_,_,_=link
    q=Outbox(tmp_path/'cache.sqlite',organization='org',unit='beat',actor='field',set_id='a')
    class Invalid:
        def read(self,run):return scenario('other')
    with pytest.raises(ValueError):q.stage(run='adapter',keys=keys['a'],source=Invalid())
    assert q.status()['pending']==0
