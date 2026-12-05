from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from app.auth import Principal, Role, issue_token
from app.device_provisioning import make_device_provision_router
from app.virtual_edge import DEVICES, DeviceKey, ReceiptError
from app.virtual_signed_intake import make_signed_router
from test_asu01_integration import system
from test_set_bound_telemetry import multi, migrate, run

BASE='/api/v1/forest/units/beat/asu-sets/c/devices'


def headers(user,role,org='org'):
    return {'Authorization':'Bearer '+issue_token(Principal(user,org,role))}


@pytest.fixture
def lab(multi):
    engine,_,_,_,_,field=multi
    with engine.begin() as c:
        for sql in ("INSERT INTO users VALUES ('it','org','FOREST_IT',true)",
                    "INSERT INTO forest_context_grants VALUES ('org','beat','it',true)",
                    "INSERT INTO forest_asu_sets VALUES ('org','beat','c','Set C',true)",
                    "INSERT INTO forest_asu_set_grants VALUES ('org','beat','c','it',true),('org','beat','c','reviewer',true),('org','beat','c','field',true)",
                    "INSERT INTO forest_device_admin_grants VALUES ('org','beat','c','it','REGISTER',true),('org','beat','c','reviewer','APPROVE',true),('org','beat','c','it','REVOKE',true)"):
            c.execute(text(sql))
    app=FastAPI(); app.include_router(make_device_provision_router(engine,simulation=True)); app.include_router(make_signed_router(engine,simulation=True))
    keys={d:DeviceKey('c-'+d,Ed25519PrivateKey.generate()) for d in DEVICES}
    with TestClient(app) as c:
        yield engine,c,keys,headers('it',Role.FOREST_IT),headers('reviewer',Role.FOREST_SUPERVISOR),field


def payload(d,k):
    return dict(key_id=k.key_id,operator='field',device=d,public_key_hex=k.private_key.public_key().public_bytes_raw().hex())


def register(c,keys,it,d='camera-01'):
    r=c.post(BASE,headers=it,json=payload(d,keys[d])); assert r.status_code==201,r.text
    return r.json()


def decision(c,row,h,action='approve-test',**changes):
    return c.post(BASE+'/'+row['key']+'/'+action,headers=h,json={'digest':row['digest']}|changes)


def test_register_approve_transmit_revoke(lab):
    e,c,keys,it,supervisor,field=lab
    rows=[register(c,keys,it,d) for d in sorted(keys)]
    assert all(not r['active'] and not r['physical_activation_authorized'] for r in rows)
    with pytest.raises(ReceiptError): run(c,keys,field,'c')
    for row in rows:
        r=decision(c,row,supervisor);assert r.status_code==200,r.text
        assert r.json()['active'] and not r.json()['physical_activation_authorized']
    assert len(run(c,keys,field,'c')['receipts'])==5
    r=decision(c,rows[0],it,'revoke-test');assert r.status_code==200 and not r.json()['active']
    assert decision(c,rows[0],supervisor).status_code==409
    with pytest.raises(ReceiptError): run(c,keys,field,'c')
    with e.connect() as db: assert db.execute(text("SELECT count(*) FROM virtual_device_provision_records r JOIN virtual_device_keys k ON k.id=r.key_id WHERE k.set_id='c'")).scalar_one()==3


def test_role_and_scope(lab):
    _,c,keys,it,supervisor,field=lab;p=payload('camera-01',keys['camera-01'])
    assert c.post(BASE,json=p).status_code==401
    for h in (field,supervisor,headers('it',Role.ADMIN)):
        assert c.post(BASE,headers=h,json=p).status_code==403
    assert c.post(BASE.replace('/c/','/a/'),headers=it,json=p).status_code==404
    assert c.post(BASE,headers=headers('it',Role.FOREST_IT,'other'),json=p).status_code==404
    row=register(c,keys,it)
    assert decision(c,row,it).status_code==403
    assert decision(c,row,supervisor,digest='a'*64).status_code==409
    assert c.post(BASE,headers=it,json=p).status_code==409


@pytest.mark.parametrize('table,where',[('forest_device_admin_grants',"user_id='it' AND action='REGISTER'"),('forest_asu_set_grants',"user_id='field' AND set_id='c'"),('forest_observation_grants',"user_id='field'"),('users',"id='it'")])
def test_revoked_prerequisite(lab,table,where):
    e,c,keys,it,supervisor,_=lab;row=register(c,keys,it)
    with e.begin() as db: db.execute(text('UPDATE '+table+' SET active=false WHERE '+where))
    assert decision(c,row,supervisor).status_code==404


def test_revoke_pending_and_tamper(lab):
    e,c,keys,it,supervisor,_=lab;row=register(c,keys,it)
    assert decision(c,row,it,'revoke-test').status_code==200
    assert decision(c,row,supervisor).status_code==409
    with e.begin() as db: db.execute(text("UPDATE virtual_device_keys SET public_key_hex=:pub WHERE id=:id"),{'pub':'a'*64,'id':row['key']})
    assert decision(c,row,supervisor).status_code==409
