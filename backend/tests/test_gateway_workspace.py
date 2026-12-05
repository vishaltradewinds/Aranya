import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.gateway_workspace import make_gateway_workspace_router
from app.auth import Role
from test_asu01_integration import system
from test_set_bound_telemetry import multi,migrate
from test_gateway_diagnostics import lab,register,decision,send,headers

PATH='/api/v1/forest/units/beat/gateway-workspace'

@pytest.fixture
def workspace(lab):
    engine,*_=lab
    migrate(engine,'0016_gateway_read_grants')
    app=FastAPI();app.include_router(make_gateway_workspace_router(engine,simulation=True))
    with TestClient(app) as client:yield engine,client

def grant(engine,user):
    with engine.begin() as db:
        db.execute(text("INSERT INTO forest_gateway_read_grants VALUES ('org','beat','a',:user,true)"),{'user':user})

def test_explicit_read_grant_and_lifecycle(lab,workspace):
    engine,c=workspace
    _,_,_,it,reviewer,field=lab
    assert c.get(PATH).status_code==401
    assert c.get(PATH,headers=field).json()['items']==[]
    grant(engine,'field');grant(engine,'fixture-it');grant(engine,'reviewer')
    result=c.get(PATH,headers=it)
    assert result.status_code==200 and result.headers['cache-control']=='no-store'
    assert result.json()['items'][0]['can_register'] is True
    row=register(lab)
    def current(h):
        result=c.get(PATH,headers=h)
        assert result.status_code==200,result.text
        body=result.json()
        assert body['physical_health_verified'] is False and body['physical_activation_authorized'] is False
        assert [s['id'] for s in body['items']]==['a']
        return body['items'][0]['keys'][0]
    pending=current(reviewer)
    assert pending['status']=='PENDING' and pending['can_approve'] is True
    assert current(field)['binding_sha256'] is None
    assert decision(lab,row).status_code==200
    receipt=send(lab).json()
    approved=current(field)
    assert approved['status']=='APPROVED'
    assert approved['latest_verified_receipt']['payload_sha256']==receipt['payload_sha256']
    assert approved['physical_connectivity'] is None and approved['edge_queue_depth'] is None
    assert 'public_key_hex' not in approved and 'payload_hex' not in str(approved)
    assert decision(lab,row,'revoke-test').status_code==200
    revoked=current(field)
    assert revoked['status']=='REVOKED' and revoked['latest_verified_receipt']==approved['latest_verified_receipt']

@pytest.mark.parametrize('table,where',[('forest_gateway_read_grants',"user_id='field'"),('forest_asu_set_grants',"user_id='field' AND set_id='a'"),('forest_context_grants',"user_id='field'"),('users',"id='field'")])
def test_read_revocation(lab,workspace,table,where):
    e,c=workspace;field=lab[-1];grant(e,'field')
    assert len(c.get(PATH,headers=field).json()['items'])==1
    with e.begin() as db:db.execute(text('UPDATE '+table+' SET active=false WHERE '+where))
    assert c.get(PATH,headers=field).json()['items']==[]

def test_no_cross_scope_or_privileged_role_bypass(lab,workspace):
    e,c=workspace;grant(e,'field')
    assert c.get(PATH,headers=headers('field',Role.FOREST_FIELD,'other')).json()['items']==[]
    assert c.get(PATH.replace('/beat/','/elsewhere/'),headers=lab[-1]).json()['items']==[]
    assert c.get(PATH,headers=headers('field',Role.ADMIN)).status_code==403

def test_forged_historical_evidence_rejected(lab,workspace):
    e,c=workspace;grant(e,'field');row=register(lab);assert decision(lab,row).status_code==200
    assert send(lab).status_code==201
    with e.begin() as db:
        db.execute(text('DROP TRIGGER aranya_forest_gateway_diagnostic_receipts_update'))
        db.execute(text("UPDATE forest_gateway_diagnostic_receipts SET signature_hex=:s"),{'s':'0'*128})
    assert c.get(PATH,headers=lab[-1]).status_code==409
