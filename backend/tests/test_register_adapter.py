from datetime import datetime, timezone
import pytest
from sqlalchemy import text
from app.register_adapter import RegisterSource
from app.edge_outbox import Outbox
from app.mqtt_link import make_transport
from test_mqtt_link import link
from test_set_bound_telemetry import multi
from test_asu01_integration import system


def source(**overrides):
    return RegisterSource(**(dict(profile='SYNTHETIC-WX-1',registers=[65524,450,123,12],run='register',sequence=1,
        observed_at=datetime(2026,1,1,tzinfo=timezone.utc),quality='SUSPECT')|overrides))


def test_signed_scale_and_provenance():
    f=source().read('register')[0]
    assert [m.value for m in f.measurements]==[-1.2,45.0,1.23,1.2]
    assert all(m.calibration_ref=='SYNTHETIC-WX-1' and m.quality=='SUSPECT' for m in f.measurements)
    assert f.observation() is None
    air=source(profile='SYNTHETIC-AIR-1',registers=[123,12]).read('register')[0]
    assert air.device=='gas-01' and [m.value for m in air.measurements]==[12.3,1.2]


@pytest.mark.parametrize('change',[{'profile':'OEM-X'},{'registers':[1]},{'registers':[True,1,1,1]},{'registers':[-1,1,1,1]},{'registers':[65536,1,1,1]},{'registers':[1,2000,1,1]},{'observed_at':datetime(2026,1,1)},{'quality':'CERTIFIED'}])
def test_invalid_registers(change):
    with pytest.raises(ValueError):source(**change)


def test_register_to_receipt(tmp_path,link):
    engine,keys,bindings,_,_,exchange=link
    q=Outbox(tmp_path/'queue.sqlite',organization='org',unit='beat',actor='field',set_id='a')
    q.stage(run='register',keys=keys['a'],source=source())
    assert q.drain(make_transport(bindings,exchange))['delivered']==1
    with engine.connect() as db:
        assert db.execute(text("SELECT count(*) FROM virtual_signed_events WHERE run='register' AND observation_id IS NULL")).scalar_one()==1


def test_signed_register_provenance_and_historical_format():
    import json
    from app.virtual_lab import VirtualFrame
    old=source().read('register')[0]
    assert 'register_evidence' not in old.model_dump(mode='json')
    raw=source(include_source=True).read('register')[0]
    doc=raw.model_dump(mode='json')
    assert doc['register_evidence']=={'profile':'SYNTHETIC-WX-1','registers':[65524,450,123,12],'quality':'SUSPECT'}
    assert VirtualFrame.model_validate_json(json.dumps(doc))==raw
    assert raw.measurements==old.measurements
    for mutation in ('raw','profile','value','quality','boolean'):
        changed=json.loads(json.dumps(doc))
        if mutation=='raw': changed['register_evidence']['registers'][0]=65525
        elif mutation=='profile': changed['register_evidence']['profile']='OEM-X'
        elif mutation=='value': changed['measurements'][0]['value']=1.0
        elif mutation=='quality': changed['register_evidence']['quality']='SIMULATED_OK'
        else: changed['register_evidence']['registers'][0]=True
        with pytest.raises(ValueError):
            VirtualFrame.model_validate_json(json.dumps(changed))


def test_register_provenance_to_signed_receipt(tmp_path,link):
    import json
    from hashlib import sha256
    engine,keys,bindings,_,_,exchange=link
    q=Outbox(tmp_path/'raw-register.sqlite',organization='org',unit='beat',actor='field',set_id='a')
    src=source(include_source=True)
    for _ in range(2):
        q.stage(run='register',keys=keys['a'],source=src)
        assert q.drain(make_transport(bindings,exchange))['delivered']==1
    with engine.connect() as db:
        rows=db.execute(text("SELECT payload_hex,payload_sha256,observation_id FROM virtual_signed_events WHERE run='register'")).all()
        assert len(rows)==1
        raw=bytes.fromhex(rows[0][0])
        assert sha256(raw).hexdigest()==rows[0][1] and rows[0][2] is None
        assert json.loads(raw)['frame']['register_evidence']['registers']==[65524,450,123,12]
