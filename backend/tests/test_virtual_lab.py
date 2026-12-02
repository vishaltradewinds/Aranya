from datetime import datetime, timezone
import pytest
from pydantic import ValidationError
from sqlalchemy import text
from app.auth import Principal, Role, issue_token
from app.virtual_lab import VirtualFrame, scenario
from test_wildfire_observation import db, base_engine, client, count


def send(c, frame, org='a', user='u', unit='beat'):
    payload = frame.observation()
    assert payload is not None
    token = issue_token(Principal(user, org, Role.FOREST_FIELD))
    return c.post(f'/api/v1/wildfire/units/{unit}/observations', json=payload,
                  headers={'Authorization': 'Bearer '+token})


def test_device_to_database_and_replay(db):
    frames = scenario('acceptance')
    assert len(frames) == 5
    anomalies = [x for x in frames if x.observation() is not None]
    assert len(anomalies) == 3
    c = client(db)
    first = [send(c, f) for f in anomalies]
    assert [r.status_code for r in first] == [201]*3
    assert all(r.json()['simulated'] and r.json()['status']=='OBSERVATION_ONLY' for r in first)
    repeated = [send(c, f) for f in anomalies]
    assert [r.status_code for r in repeated] == [200]*3
    assert [r.json() for r in first] == [r.json() for r in repeated]
    with db.connect() as conn:
        rows = conn.execute(text('SELECT client_event_id, kind, simulated FROM wildfire_observations ORDER BY client_event_id')).all()
    assert len(rows) == 3
    assert {r[1] for r in rows} == {'SMOKE','HEAT'}
    assert all(r[2] for r in rows)


def test_conflicting_device_event(db):
    c = client(db)
    frame = scenario('conflict')[-1]
    assert send(c, frame).status_code == 201
    assert send(c, frame.model_copy(update={'signal':'SMOKE'})).status_code == 409
    assert count(db) == 1


def test_scope_and_revocation(db):
    c = client(db)
    f = scenario('scope')[-1]
    assert send(c, f, org='b').status_code == 404
    assert send(c, f).status_code == 201
    with db.begin() as conn:
        conn.execute(text("UPDATE forest_observation_grants SET active=false WHERE user_id='u'"))
    assert send(c, f).status_code == 404
    assert count(db) == 1


def test_no_production_intake(db):
    assert send(client(db, False), scenario('disabled')[-1]).status_code == 403
    assert count(db) == 0


@pytest.mark.parametrize('changes',[{'run':'../bad'}, {'sequence':0}, {'sequence':10001}, {'device':'unknown'}, {'simulated':False}, {'signal':'CONFIRMED'}, {'observed_at':datetime(2026,1,1)}, {'extra':'bad'}])
def test_invalid_frame(changes):
    data = dict(run='test', device='camera-01', sequence=1, observed_at=datetime.now(timezone.utc), signal='SMOKE')
    with pytest.raises(ValidationError):
        VirtualFrame(**(data | changes))


def test_determinism_and_no_alert_weather():
    assert scenario('repeat') == scenario('repeat')
    assert scenario('repeat')[0].observation() is None
    assert scenario('repeat')[1].observation() is None
    gas = scenario('repeat')[2]
    with pytest.raises(ValueError):
        gas.model_copy(update={'signal':'HEAT'}).observation()
