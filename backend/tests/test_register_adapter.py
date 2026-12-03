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
