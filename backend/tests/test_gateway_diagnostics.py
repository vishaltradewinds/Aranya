from hashlib import sha256
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.auth import Principal,Role,issue_token
from app.gateway_diagnostics import make_gateway_router
from app.edge_oem_capture import capture
from app.signed_oem_diagnostics import sign_capture
from app.oem_interoperability import PROFILES
from test_asu01_integration import system
from test_set_bound_telemetry import multi,migrate

BASE='/api/v1/forest/units/beat/asu-sets/a/gateway-keys'
SCOPE=dict(organization_id='org',unit_id='beat',set_id='a')
IDENT=dict(actor_id='field',gateway_id='gateway-a',key_id='gateway-key-a')

def headers(user,role,org='org'):
    return {'Authorization':'Bearer '+issue_token(Principal(user,org,role))}

@pytest.fixture
def lab(multi):
    engine,_,_,_,_,field=multi
    migrate(engine,'0015_gateway_diagnostics')
    with engine.begin() as db:
        db.execute(text("""INSERT INTO forest_gateway_grants VALUES
            ('org','beat','a','fixture-it','REGISTER',true),
            ('org','beat','a','fixture-it','REVOKE',true),
            ('org','beat','a','reviewer','APPROVE',true),
            ('org','beat','a','field','SUBMIT',true)"""))
    app=FastAPI();app.include_router(make_gateway_router(engine,simulation=True))
    with TestClient(app) as client:
        yield engine,client,Ed25519PrivateKey.generate(),headers('fixture-it',Role.FOREST_IT),headers('reviewer',Role.FOREST_SUPERVISOR),field

def registration(key):
    return dict(key_id=IDENT['key_id'],operator_id=IDENT['actor_id'],gateway_id=IDENT['gateway_id'],
        public_key_hex=key.public_key().public_bytes_raw().hex())

def register(lab):
    _,c,key,it,_,_=lab
    response=c.post(BASE,headers=it,json=registration(key))
    assert response.status_code==201,response.text
    return response.json()

def decision(lab,row,action='approve-test',h=None,**extra):
    _,c,_,it,reviewer,_=lab
    return c.post(BASE+'/'+row['key_id']+'/'+action,headers=h or (reviewer if action=='approve-test' else it),
        json={'binding_sha256':row['binding_sha256'],**extra})

def packet(key,*,profiles=None,sequence=1,run='diagnostic-run',**scope):
    s={**SCOPE,**scope}
    data=capture(**s,run=run,sequence=sequence,profiles=list(PROFILES) if profiles is None else profiles)
    return sign_capture(data,**s,**IDENT,private_key=key)

def send(lab,record=None,**kw):
    _,c,key,_,_,field=lab
    return c.post(BASE+'/'+IDENT['key_id']+'/diagnostics',headers=field,json=packet(key,**kw) if record is None else record)

def test_gateway_lifecycle_and_canonical_receipt(lab):
    engine,_,key,_,_,_=lab
    with engine.connect() as db:
        old=(db.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one(),
             db.execute(text('SELECT count(*) FROM wildfire_observations')).scalar_one())
    assert send(lab).status_code==404
    row=register(lab)
    assert row['test_approved'] is False
    assert send(lab).status_code==401
    approved=decision(lab,row)
    assert approved.status_code==200 and approved.json()['test_approved'] is True
    original=packet(key)
    response=send(lab,original)
    assert response.status_code==201,response.text
    receipt=response.json()
    assert receipt['status']=='DIAGNOSTIC_FIXTURE_ONLY'
    assert receipt['payload_sha256']==sha256(bytes.fromhex(original['payload_hex'])).hexdigest()
    assert receipt['credential_registry_checked'] is True and receipt['current_authorization_verified'] is True
    assert receipt['observation_id'] is None and receipt['physical_units_tested']==0
    for flag in ('operational_ingestion_authorized','scientific_use_authorized','physical_activation_authorized'):
        assert receipt[flag] is False
    replay=send(lab,original)
    assert replay.status_code==200 and replay.json()==receipt
    assert send(lab,profiles=[next(iter(PROFILES))]).status_code==409
    assert decision(lab,row,'revoke-test').json()['test_approved'] is False
    assert send(lab,original).status_code==401
    assert send(lab,sequence=2).status_code==401
    assert decision(lab,row).status_code==409
    with engine.connect() as db:
        assert db.execute(text('SELECT count(*) FROM forest_gateway_diagnostic_receipts')).scalar_one()==1
        assert (db.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one(),
                db.execute(text('SELECT count(*) FROM wildfire_observations')).scalar_one())==old

def test_gateway_explicit_grants_and_role(lab):
    _,c,key,it,reviewer,field=lab
    p=registration(key)
    assert c.post(BASE,json=p).status_code==401
    assert c.post(BASE,headers=field,json=p).status_code==403
    assert c.post(BASE,headers=reviewer,json=p).status_code==403
    assert c.post(BASE.replace('/a/','/b/'),headers=it,json=p).status_code==404
    assert c.post(BASE,headers=headers('fixture-it',Role.FOREST_IT,'other'),json=p).status_code==404
    row=register(lab)
    assert c.post(BASE,headers=it,json=p).status_code==409
    assert c.post(BASE,headers=it,json={**p,'key_id':'other-key'}).status_code==409
    assert decision(lab,row,h=it).status_code==403
    assert decision(lab,row,binding_sha256='a'*64).status_code==409
    assert decision(lab,row).status_code==200
    assert send(lab,packet(Ed25519PrivateKey.generate())).status_code==401
    assert send(lab,packet(key,set_id='b')).status_code==401

@pytest.mark.parametrize('table,where',[
    ('forest_gateway_grants',"user_id='field' AND action='SUBMIT'"),
    ('forest_asu_set_grants',"user_id='field' AND set_id='a'"),
    ('forest_context_grants',"user_id='field'"),
    ('forest_asu_sets',"id='a'"),
    ('forest_units',"id='beat'"),
    ('users',"id='field'"),
])
def test_current_authority_rechecked_on_replay(lab,table,where):
    engine,*_=lab
    row=register(lab);assert decision(lab,row).status_code==200
    assert send(lab).status_code==201
    with engine.begin() as db:db.execute(text('UPDATE '+table+' SET active=false WHERE '+where))
    assert send(lab).status_code==404
    with engine.connect() as db:assert db.execute(text('SELECT count(*) FROM forest_gateway_diagnostic_receipts')).scalar_one()==1

def test_registrar_revocation_and_pending_key_terminal_revoke(lab):
    engine,*_=lab;row=register(lab)
    with engine.begin() as db:
        db.execute(text("UPDATE forest_gateway_grants SET active=false WHERE action='REGISTER'"))
    assert decision(lab,row).status_code==404
    assert decision(lab,row,'revoke-test').status_code==200
    assert decision(lab,row).status_code==409

@pytest.mark.parametrize('sql',[
    "UPDATE forest_gateway_keys SET public_key_hex='changed'",
    "UPDATE forest_gateway_keys SET approved_by=NULL,approved_at=NULL",
    "DELETE FROM forest_gateway_keys",
    "UPDATE forest_gateway_diagnostic_receipts SET capture_sha256=payload_sha256",
    "DELETE FROM forest_gateway_diagnostic_receipts",
])
def test_ordinary_database_mutation_guards(lab,sql):
    engine,*_=lab;row=register(lab)
    assert decision(lab,row).status_code==200
    assert send(lab).status_code==201
    with pytest.raises(IntegrityError):
        with engine.begin() as db:db.execute(text(sql))
    assert send(lab).status_code==200

def test_simulation_disabled(lab):
    engine,_,key,it,_,_=lab
    app=FastAPI();app.include_router(make_gateway_router(engine,simulation=False))
    assert TestClient(app).post(BASE,headers=it,json=registration(key)).status_code==403
