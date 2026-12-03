"""Actual JWT, migrations 0003-0009 and signed two-set intake on SQLite."""
import importlib.util
from pathlib import Path
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from app.virtual_edge import DEVICES, DeviceKey, ReceiptError, send_set
from app.virtual_signed_intake import make_signed_router
from test_asu01_integration import system, transmit


def migrate(engine, name):
    path = Path(__file__).resolve().parents[1] / 'alembic/versions' / (name + '.py')
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    with engine.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            m.upgrade()


def run(client, keys, headers, set_id, *, run='multi'):
    def send(path, packet):
        r = client.post(path, json=packet, headers=headers)
        return r.status_code, r.json()
    return send_set(run=run, organization='org', unit='beat', actor='field', keys=keys, send=send, set_id=set_id)


@pytest.fixture
def multi(system):
    engine, legacy, old_keys, field, _ = system
    transmit(legacy, old_keys, field)
    with engine.connect() as c:
        historical = c.execute(text('SELECT * FROM virtual_signed_events ORDER BY key_id,run,sequence')).all()
    migrate(engine, '0008_asu_sets')
    migrate(engine, '0009_set_device_binding')
    keys = {s:{d:DeviceKey(s+'-'+d,Ed25519PrivateKey.generate()) for d in DEVICES} for s in ('a','b')}
    with engine.begin() as c:
        assert c.execute(text('SELECT * FROM virtual_signed_events ORDER BY key_id,run,sequence')).all() == historical
        assert c.execute(text('SELECT count(*) FROM virtual_device_keys WHERE active=true')).scalar_one() == 0
        for s, devices in keys.items():
            c.execute(text("INSERT INTO forest_asu_sets VALUES ('org','beat',:s,:s,true)"),{'s':s})
            c.execute(text("INSERT INTO forest_asu_set_grants VALUES ('org','beat',:s,'field',true)"),{'s':s})
            for device,key in devices.items():
                c.execute(text("INSERT INTO virtual_device_keys(id,organization_id,unit_id,actor_id,device,public_key_hex,active,set_id) VALUES (:key,'org','beat','field',:d,:pub,true,:s)"),dict(key=key.key_id,d=device,pub=key.private_key.public_key().public_bytes_raw().hex(),s=s))
    migrate(engine, '0010_device_provisioning')
    migrate(engine, '0011_device_reception')
    app=FastAPI();app.include_router(make_signed_router(engine,simulation=True))
    with TestClient(app) as client:
        yield engine,client,legacy,keys,old_keys,field


def test_two_sets_same_actor_same_run_and_replay(multi):
    engine,c,_,keys,_,field=multi
    first=[run(c,keys[s],field,s) for s in ('a','b')]
    for s,result in zip(('a','b'),first):
        assert [x['http_status'] for x in result['receipts']]==[201]*5
        again=run(c,keys[s],field,s)
        assert [x['http_status'] for x in again['receipts']]==[200]*5
        assert [x['observation_id'] for x in again['receipts']]==[x['observation_id'] for x in result['receipts']]
    with engine.connect() as db:
        assert db.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one()==15
        assert db.execute(text('SELECT count(*) FROM wildfire_observations')).scalar_one()==9


def test_cross_set_and_legacy_denied(multi):
    engine,c,legacy,keys,old_keys,field=multi
    for client, mapping, s in ((c,keys['a'],'b'),(c,old_keys,None),(legacy,old_keys,None),(legacy,keys['a'],None)):
        with pytest.raises(ReceiptError): run(client,mapping,field,s)
    with engine.connect() as db: assert db.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one()==5


@pytest.mark.parametrize('table,clause',[('forest_asu_sets',"id='a'"),('forest_asu_set_grants',"set_id='a'"),('virtual_device_keys',"set_id='a'")])
def test_per_set_revocation_does_not_disable_other_set(multi,table,clause):
    engine,c,_,keys,_,field=multi
    run(c,keys['a'],field,'a')
    with engine.begin() as db: db.execute(text('UPDATE '+table+' SET active=false WHERE '+clause))
    with pytest.raises(ReceiptError): run(c,keys['a'],field,'a')
    assert len(run(c,keys['b'],field,'b')['receipts'])==5


def test_database_prevents_legacy_reactivation_and_wrong_set(multi):
    engine,*_=multi
    with pytest.raises(IntegrityError):
        with engine.begin() as c: c.execute(text("UPDATE virtual_device_keys SET active=true WHERE set_id IS NULL"))
    with pytest.raises(IntegrityError):
        with engine.begin() as c: c.execute(text("UPDATE virtual_device_keys SET set_id='missing' WHERE set_id='a'"))
    with pytest.raises(IntegrityError):
        with engine.begin() as c: c.execute(text("UPDATE virtual_device_keys SET device='bad' WHERE set_id='a'"))
