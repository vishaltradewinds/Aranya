import importlib.util
from pathlib import Path
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.auth import Principal, Role, issue_token
from app.virtual_lab import scenario
from app.virtual_signed_intake import DOMAIN, SignedPayload, make_signed_router
from app.wildfire_observation import make_observation_router
from test_wildfire_observation import db, base_engine, count


@pytest.fixture
def lab(db):
    path = Path(__file__).resolve().parents[1] / 'alembic/versions/0004_virtual_device_telemetry.py'
    spec = importlib.util.spec_from_file_location('device_migration', path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    keys = {f.device: Ed25519PrivateKey.generate() for f in scenario('lab')}
    with db.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            m.upgrade()
        for device, key in keys.items():
            c.execute(text("INSERT INTO virtual_device_keys VALUES (:id,'a','beat','u',:device,:pub,true)"),
                      dict(id=device, device=device, pub=key.public_key().public_bytes_raw().hex()))
    return db, keys


def client(db, simulation=True):
    app = FastAPI()
    app.include_router(make_signed_router(db, simulation=simulation, legacy_fixture=True))
    app.include_router(make_observation_router(db, simulation=simulation))
    return TestClient(app)


def packet(frame, key, **changes):
    p = SignedPayload(**(dict(organization_id='a',unit_id='beat',actor_id='u',key_id=frame.device,frame=frame) | changes))
    raw = p.canonical()
    return dict(payload_hex=raw.hex(),signature_hex=key.sign(DOMAIN+raw).hex())


def post(c, payload, user='u', org='a', role=Role.FOREST_FIELD, unit='beat'):
    return c.post(f'/api/v1/virtual-lab/units/{unit}/telemetry',json=payload,
                  headers={'Authorization':'Bearer '+issue_token(Principal(user,org,role))})


def receipts(db):
    with db.connect() as c:
        return c.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one()


def test_signed_scenario_replay(lab):
    db,keys=lab
    packets=[packet(f,keys[f.device]) for f in scenario('signed')]
    with client(db) as c:
        first=[post(c,p) for p in packets]
        assert [r.status_code for r in first]==[201]*5
        assert [r.json()['status'] for r in first]==['TELEMETRY_ONLY']*2+['OBSERVATION_ONLY']*3
    with client(db) as c:
        second=[post(c,p) for p in packets]
        assert [r.status_code for r in second]==[200]*5
        assert [r.json() for r in first]==[r.json() for r in second]
    assert receipts(db)==5 and count(db)==3


def test_conflicting_signed_frame(lab):
    db,keys=lab
    f=scenario('conflict')[-1]
    with client(db) as c:
        assert post(c,packet(f,keys[f.device])).status_code==201
        assert post(c,packet(f.model_copy(update={'signal':'SMOKE'}),keys[f.device])).status_code==409
    assert receipts(db)==1 and count(db)==1


@pytest.mark.parametrize('case,expected',[('wrong-key',401),('tamper',401),('unknown-key',401),('wrong-org',404),('wrong-unit',404),('wrong-actor',404),('legacy',403),('disabled',403),('noncanonical',422),('bad-hex',422)])
def test_rejected_packet(lab,case,expected):
    db,keys=lab
    f=scenario('rejected')[-1]
    p=packet(f,keys[f.device]); kwargs={}
    if case=='wrong-key': p=packet(f,keys['gas-01'])
    elif case=='tamper': p['signature_hex']='00'*64
    elif case=='unknown-key': p=packet(f,keys[f.device],key_id='unknown')
    elif case=='wrong-org': kwargs['org']='b'
    elif case=='wrong-unit': kwargs['unit']='root'
    elif case=='wrong-actor': kwargs['user']='v'
    elif case=='legacy': kwargs['role']=Role.ADMIN
    elif case=='noncanonical': p['payload_hex']=(bytes.fromhex(p['payload_hex'])+b' ').hex()
    elif case=='bad-hex': p['payload_hex']='abc'
    with client(db,simulation=case!='disabled') as c:
        assert post(c,p,**kwargs).status_code==expected
    assert receipts(db)==0 and count(db)==0


@pytest.mark.parametrize('sql,expected',[("UPDATE virtual_device_keys SET active=false WHERE id='camera-01'",401),("UPDATE forest_observation_grants SET active=false WHERE user_id='u'",404),("UPDATE users SET active=false WHERE id='u'",404)])
def test_revocation_replay(lab,sql,expected):
    db,keys=lab; f=scenario('revoke')[-1]; p=packet(f,keys[f.device])
    with client(db) as c:
        assert post(c,p).status_code==201
        with db.begin() as conn: conn.execute(text(sql))
        assert post(c,p).status_code==expected
    assert receipts(db)==1 and count(db)==1


def test_direct_reserved_id_denied(lab):
    db,keys=lab; f=scenario('reserved')[-1]
    p=f.observation(); p['client_event_id']='signed:camera-01:reserved:5'
    with client(db) as c:
        r=c.post('/api/v1/wildfire/units/beat/observations',json=p,headers={'Authorization':'Bearer '+issue_token(Principal('u','a',Role.FOREST_FIELD))})
        assert r.status_code==422
        assert post(c,packet(f,keys[f.device])).status_code==201
    assert receipts(db)==1 and count(db)==1


def test_device_binding(lab):
    db,keys=lab; f=scenario('binding')[-1]
    with client(db) as c:
        assert post(c,packet(f,keys['gas-01'],key_id='gas-01')).status_code==401
    assert receipts(db)==0 and count(db)==0


def test_atomic_conflict_rollback(lab):
    db,keys=lab; f=scenario('collision')[-1]
    with db.begin() as conn:
        conn.execute(text("""INSERT INTO wildfire_observations VALUES
            ('old','a','beat','u','signed:camera-01:collision:5','HEAT',
             '2026-01-01T00:00:05+00:00','2026-01-01T00:00:05+00:00','old','old',true)"""))
    with client(db) as c:
        assert post(c,packet(f,keys[f.device])).status_code==409
    assert receipts(db)==0 and count(db)==1
