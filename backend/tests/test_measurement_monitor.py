import json
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.auth import Principal, Role, issue_token
from app.measurement_monitor import make_measurement_router
from app.edge_outbox import Outbox
from app.edge_adapter import FixtureSource
from app.mqtt_link import make_transport
from test_mqtt_link import link
from test_asu01_integration import system
from test_set_bound_telemetry import multi
from test_sensor_measurement import frame

BASE='/api/v1/forest/units/beat/asu-sets/a/devices/a-weather-01/measurements'

def headers(user='field',role=Role.FOREST_FIELD,org='org'):
    return {'Authorization':'Bearer '+issue_token(Principal(user,org,role))}

@pytest.fixture
def lab(tmp_path,link):
    engine,keys,bindings,_,_,exchange=link
    source=tmp_path/'frames.json'; a=frame(); b=frame(); b['sequence']=3
    source.write_text(json.dumps({'format':'ARANYA-SYNTHETIC-FRAMES/1','frames':[a,b]}))
    q=Outbox(tmp_path/'queue.sqlite',organization='org',unit='beat',actor='field',set_id='a')
    q.stage(run='measure',keys=keys['a'],source=FixtureSource(source))
    assert q.drain(make_transport(bindings,exchange))['delivered']==2
    app=FastAPI();app.include_router(make_measurement_router(engine,simulation=True))
    with TestClient(app) as client: yield engine,client

def test_projection_and_cursor(lab):
    _,c=lab;r=c.get(BASE,headers=headers(),params={'run':'measure','limit':1})
    assert r.status_code==200,r.text
    x=r.json();assert x['items'][0]['measurements']==frame()['measurements']
    assert x['has_more'] and x['next_after']==2 and x['scanned']==1
    assert not x['physical_calibration_verified'] and r.headers['cache-control']=='no-store'
    r=c.get(BASE,headers=headers(),params={'run':'measure','after':x['next_after']})
    assert r.json()['items'][0]['sequence']==3 and not r.json()['has_more']
    assert 'signature_hex' not in r.text and 'public_key_hex' not in r.text

@pytest.mark.parametrize('target',[BASE.replace('/a/','/b/'),BASE.replace('/beat/','/other/'),BASE.replace('a-weather-01','b-weather-01')])
def test_wrong_scope(lab,target):
    _,c=lab;assert c.get(target,headers=headers(),params={'run':'measure'}).status_code==404

def test_identity_and_role(lab):
    _,c=lab
    assert c.get(BASE,params={'run':'measure'}).status_code==401
    assert c.get(BASE,headers=headers(role=Role.FOREST_IT),params={'run':'measure'}).status_code==403
    assert c.get(BASE,headers=headers(org='other'),params={'run':'measure'}).status_code==404
    assert c.get(BASE,headers=headers(role=Role.FOREST_SCIENCE),params={'run':'measure'}).status_code==404

@pytest.mark.parametrize('table,where',[('forest_asu_set_grants',"set_id='a' AND user_id='field'"),('forest_context_grants',"user_id='field'"),('users',"id='field'"),('forest_asu_sets',"id='a'")])
def test_revoked_read_scope(lab,table,where):
    e,c=lab
    with e.begin() as db: db.execute(text('UPDATE '+table+' SET active=false WHERE '+where))
    assert c.get(BASE,headers=headers(),params={'run':'measure'}).status_code==404

@pytest.mark.parametrize('mutation',["UPDATE virtual_signed_events SET payload_sha256='bad' WHERE run='measure'", "UPDATE virtual_signed_events SET signature_hex='00' WHERE run='measure'", "UPDATE virtual_device_provision_records SET digest='bad' WHERE key_id='a-weather-01'"])
def test_integrity_fail_closed(lab,mutation):
    e,c=lab
    with e.begin() as db: db.execute(text(mutation))
    r=c.get(BASE,headers=headers(),params={'run':'measure'});assert r.status_code==409 and 'measurements' not in r.json()

def test_historical_inactive_key(lab):
    e,c=lab
    with e.begin() as db: db.execute(text("UPDATE virtual_device_keys SET active=false WHERE id='a-weather-01'"))
    r=c.get(BASE,headers=headers(),params={'run':'measure'});assert r.status_code==200 and not r.json()['credential_active'] and len(r.json()['items'])==2
