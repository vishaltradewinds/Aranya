import json
import pytest
from sqlalchemy import text
from app.virtual_lab import VirtualFrame, scenario
from app.edge_adapter import FixtureSource
from app.edge_outbox import Outbox
from app.mqtt_link import make_transport
from test_mqtt_link import link
from test_set_bound_telemetry import multi
from test_asu01_integration import system


def frame():
    row = scenario('measure')[1].model_dump(mode='json')
    row.update(signal='NORMAL', measurements=[dict(channel='air_temperature',unit='Cel',value=31.2,uncertainty=0.4,calibration_ref='SYNTHETIC-WX',quality='SIMULATED_OK'),dict(channel='relative_humidity',unit='%',value=45.0,uncertainty=2.0,calibration_ref='SYNTHETIC-WX',quality='SUSPECT')])
    return row


def parse(row):
    return VirtualFrame.model_validate_json(json.dumps(row))


def test_measurement_end_to_end(tmp_path,link):
    engine,keys,bindings,calls,_,exchange=link
    row=frame(); path=tmp_path/'frames.json';path.write_text(json.dumps({'format':'ARANYA-SYNTHETIC-FRAMES/1','frames':[row]}))
    q=Outbox(tmp_path/'cache.sqlite',organization='org',unit='beat',actor='field',set_id='a')
    q.stage(run='measure',keys=keys['a'],source=FixtureSource(path))
    assert q.drain(make_transport(bindings,exchange))['delivered']==1
    with engine.connect() as db:
        payload,observation=db.execute(text("SELECT payload_hex,observation_id FROM virtual_signed_events WHERE run='measure'")).one()
        assert json.loads(bytes.fromhex(payload))['frame']==row
        assert observation is None
        assert db.execute(text('SELECT count(*) FROM wildfire_observations')).scalar_one()==3
    q.stage(run='measure',keys=keys['a'],source=FixtureSource(path))
    assert q.drain(make_transport(bindings,exchange))['delivered']==1
    with engine.connect() as db: assert db.execute(text("SELECT count(*) FROM virtual_signed_events WHERE run='measure'")).scalar_one()==1


@pytest.mark.parametrize('mutation',['unit','range','nan','infinite','negative-uncertainty','excess-uncertainty','calibration','quality','duplicate','device','signal','empty','extra','bool','string'])
def test_invalid_measurements(mutation):
    row=frame();m=row['measurements'][0]
    if mutation=='unit':m['unit']='F'
    elif mutation=='range':m['value']=1000
    elif mutation=='nan':m['value']=float('nan')
    elif mutation=='infinite':m['uncertainty']=float('inf')
    elif mutation=='negative-uncertainty':m['uncertainty']=-1
    elif mutation=='excess-uncertainty':m['uncertainty']=1000
    elif mutation=='calibration':m['calibration_ref']='actual-certificate'
    elif mutation=='quality':m['quality']='CERTIFIED'
    elif mutation=='duplicate':row['measurements'].append(m.copy())
    elif mutation=='device':row['device']='camera-01'
    elif mutation=='signal':row['signal']='SMOKE'
    elif mutation=='empty':row['measurements']=[]
    elif mutation=='extra':m['extra']='x'
    elif mutation=='bool':m['value']=True
    elif mutation=='string':m['value']='31'
    with pytest.raises(ValueError):parse(row)


def test_legacy_frame_shape_and_numeric_only():
    old=scenario('measure')[0]
    assert 'measurements' not in old.model_dump(mode='json')
    row=frame();f=parse(row)
    assert f.model_dump(mode='json')==row and f.observation() is None
    row['measurements'][0]['quality']='INVALID'
    assert parse(row).observation() is None
