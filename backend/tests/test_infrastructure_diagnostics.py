"""Infrastructure diagnostic fixtures are isolated from scientific measurements."""
import json
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.virtual_lab import VirtualFrame, scenario
from app.edge_adapter import FixtureSource
from app.edge_outbox import Outbox
from app.mqtt_link import make_transport
from app.measurement_monitor import make_measurement_router
from test_mqtt_link import link
from test_asu01_integration import system
from test_set_bound_telemetry import multi
from test_measurement_monitor import BASE, headers


def row():
    data=scenario('infra')[1].model_dump(mode='json')
    data.update(signal='NORMAL',infrastructure_diagnostics={
        'profile':'SYNTHETIC-INFRA-1','quality':'SIMULATED_OK',
        'supply_voltage_v':12.5,'battery_charge_percent':73.0,
        'solar_input_w':20.0,'link_state':'CONNECTED','signal_strength_dbm':-81.0,
        'storage_free_percent':80.0,'queue_pending':4,'queue_blocked':1})
    return data


def test_diagnostics_signed_outbox_transport_and_projection(tmp_path,link):
    e,keys,bindings,_,_,exchange=link
    source=tmp_path/'infra.json'
    source.write_text(json.dumps({'format':'ARANYA-SYNTHETIC-FRAMES/1','frames':[row()]}))
    q=Outbox(tmp_path/'infra.sqlite',organization='org',unit='beat',actor='field',set_id='a')
    q.stage(run='infra',keys=keys['a'],source=FixtureSource(source))
    assert q.drain(make_transport(bindings,exchange))['delivered']==1
    with e.connect() as c:
        payload,obs=c.execute(text("SELECT payload_hex,observation_id FROM virtual_signed_events WHERE run='infra'")).one()
        assert obs is None and json.loads(bytes.fromhex(payload))['frame']==row()
    app=FastAPI();app.include_router(make_measurement_router(e,simulation=True))
    with TestClient(app) as c:
        r=c.get(BASE,headers=headers(),params={'run':'infra'})
        assert r.status_code==200,r.text
        data=r.json()
        assert data['items']==[] and len(data['diagnostics'])==1
        assert data['diagnostics'][0]['infrastructure_diagnostics']==row()['infrastructure_diagnostics']
        assert data['physical_calibration_verified'] is False
        assert data['physical_activation_authorized'] is False
        assert c.get(BASE.replace('/a/','/b/'),headers=headers(),params={'run':'infra'}).status_code==404


@pytest.mark.parametrize('field,value',[
    ('battery_charge_percent',101),('queue_blocked',5),('queue_pending',True),
    ('link_state','DISCONNECTED'),('supply_voltage_v',float('nan')),
    ('profile','CERTIFIED'),('storage_free_percent',-1),('solar_input_w',10001),
])
def test_invalid_diagnostic_fields(field,value):
    data=row();data['infrastructure_diagnostics'][field]=value
    with pytest.raises(ValueError):
        VirtualFrame.model_validate_json(json.dumps(data))


@pytest.mark.parametrize('field,value',[('device','camera-01'),('signal','HEAT')])
def test_isolated_diagnostic_binding(field,value):
    data=row();data[field]=value
    with pytest.raises(ValueError):
        VirtualFrame.model_validate_json(json.dumps(data))


def test_legacy_frame_and_unknown_values():
    assert 'infrastructure_diagnostics' not in scenario('infra')[0].model_dump(mode='json')
    data=row();data['infrastructure_diagnostics']={'profile':'SYNTHETIC-INFRA-1','quality':'SUSPECT'}
    frame=VirtualFrame.model_validate_json(json.dumps(data))
    assert frame.observation() is None and frame.measurements is None
    assert frame.infrastructure_diagnostics.queue_pending is None
    assert frame.infrastructure_diagnostics.link_state=='UNKNOWN'
