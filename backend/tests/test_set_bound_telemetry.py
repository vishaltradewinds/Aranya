"""Actual JWT, migrations 0003-0009 and signed two-set intake on SQLite."""
import importlib.util
from pathlib import Path
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text, inspect
from sqlalchemy.exc import IntegrityError
from app.virtual_edge import DEVICES, DeviceKey, ReceiptError, send_set
from app.virtual_signed_intake import make_signed_router
from app.device_provisioning import make_device_provision_router
from app.auth import Principal, Role, issue_token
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
    migrate(engine, '0010_device_provisioning')
    migrate(engine, '0011_device_reception')
    with engine.begin() as c:
        c.execute(text("INSERT INTO users VALUES ('fixture-it','org','FOREST_IT',true)"))
        c.execute(text("INSERT INTO forest_context_grants VALUES ('org','beat','fixture-it',true)"))
        for s in keys:
            c.execute(text("INSERT INTO forest_asu_set_grants VALUES ('org','beat',:s,'fixture-it',true),('org','beat',:s,'reviewer',true)"),{'s':s})
            c.execute(text("INSERT INTO forest_device_admin_grants VALUES ('org','beat',:s,'fixture-it','REGISTER',true),('org','beat',:s,'reviewer','APPROVE',true)"),{'s':s})
    admin=FastAPI();admin.include_router(make_device_provision_router(engine,simulation=True))
    it={'Authorization':'Bearer '+issue_token(Principal('fixture-it','org',Role.FOREST_IT))}
    reviewer={'Authorization':'Bearer '+issue_token(Principal('reviewer','org',Role.FOREST_SUPERVISOR))}
    with TestClient(admin) as c:
        for s,devices in keys.items():
            base=f'/api/v1/forest/units/beat/asu-sets/{s}/devices'
            for device,key in devices.items():
                r=c.post(base,headers=it,json=dict(key_id=key.key_id,operator='field',device=device,public_key_hex=key.private_key.public_key().public_bytes_raw().hex()))
                assert r.status_code==201,r.text
                approved=c.post(base+'/'+key.key_id+'/approve-test',headers=reviewer,json={'digest':r.json()['digest']})
                assert approved.status_code==200,approved.text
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


@pytest.mark.parametrize('mutation',[
    "DELETE FROM virtual_device_provision_records WHERE key_id='a-camera-01'",
    "UPDATE virtual_device_provision_records SET approved_by=NULL,approved_at=NULL WHERE key_id='a-camera-01'",
    "UPDATE virtual_device_provision_records SET revoked_by='fixture-it',revoked_at='2026-01-01' WHERE key_id='a-camera-01'",
    "UPDATE virtual_device_provision_records SET digest='tampered' WHERE key_id='a-camera-01'",
])
def test_active_key_without_valid_provenance_denied(multi,mutation):
    engine,c,_,keys,_,field=multi
    run(c,keys['a'],field,'a')
    with engine.begin() as db:
        db.execute(text(mutation))
        assert db.execute(text("SELECT active FROM virtual_device_keys WHERE id='a-camera-01'")).scalar_one()
    with pytest.raises(ReceiptError): run(c,keys['a'],field,'a')
    with pytest.raises(ReceiptError): run(c,keys['a'],field,'a',run='new')
    with engine.connect() as db:
        assert db.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one()==10
    assert len(run(c,keys['b'],field,'b')['receipts'])==5


def test_rebuilt_sqlite_constraints_preserved(multi):
    """0009 explicitly reinstates the reflected unnamed device-role CHECK."""
    engine,*_=multi
    with engine.connect() as c:
        checks=inspect(c).get_check_constraints('virtual_device_keys')
        by_name={row['name']:row['sqltext'] for row in checks}
        assert "device IN ('camera-01','gas-01','weather-01')" in by_name['ck_virtual_device_role']
        assert 'set_id IS NOT NULL OR active = false' in by_name['ck_virtual_device_set_required']
        assert any('sequence BETWEEN 1 AND 10000' in row['sqltext']
            for row in inspect(c).get_check_constraints('virtual_signed_events'))
        assert not c.exec_driver_sql('PRAGMA foreign_key_check').first()
    # Prove rebuilt constraints reject invalid data, including both bounds of
    # the receipt sequence domain; rollback ensures historical rows survive.
    for statement in (
        "UPDATE virtual_device_keys SET device='unrecognized-device' WHERE set_id IS NULL",
        "UPDATE virtual_signed_events SET sequence=0 WHERE sequence=1",
        "UPDATE virtual_signed_events SET sequence=10001 WHERE sequence=1",
    ):
        with pytest.raises(IntegrityError):
            with engine.begin() as c:
                c.execute(text(statement))
    with engine.connect() as c:
        assert c.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one()==5


def test_migration_refuses_unexpected_unnamed_check_before_rebuild(system):
    """An undocumented legacy CHECK must not disappear during a SQLite rebuild."""
    engine, legacy, old_keys, field, _ = system
    transmit(legacy, old_keys, field)
    migrate(engine, '0008_asu_sets')
    with engine.begin() as c:
        c.exec_driver_sql(
            'ALTER TABLE virtual_device_keys ADD COLUMN extra INTEGER CHECK (extra >= 0)')
        checks = inspect(c).get_check_constraints('virtual_device_keys')
        assert any(row['name'] is None and row['sqltext'] == 'extra >= 0' for row in checks)
        keys = c.execute(text('SELECT * FROM virtual_device_keys ORDER BY id')).all()
        receipts = c.execute(text(
            'SELECT * FROM virtual_signed_events ORDER BY key_id,run,sequence')).all()
        assert receipts
    with pytest.raises(RuntimeError, match='Unexpected unnamed device CHECK'):
        migrate(engine, '0009_set_device_binding')
    with engine.connect() as c:
        assert c.execute(text('SELECT * FROM virtual_device_keys ORDER BY id')).all() == keys
        assert c.execute(text(
            'SELECT * FROM virtual_signed_events ORDER BY key_id,run,sequence')).all() == receipts
        assert 'set_id' not in {row['name'] for row in inspect(c).get_columns('virtual_device_keys')}
        assert not c.exec_driver_sql('PRAGMA foreign_key_check').first()
