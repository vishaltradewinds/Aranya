from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.auth import Role
from app.equipment_workspace import make_equipment_workspace_router
from test_device_provisioning import lab, register, decision, headers
from test_set_bound_telemetry import multi
from test_asu01_integration import system

BASE='/api/v1/forest/units/beat/equipment-workspace'

def read(engine,h,path=BASE):
    app=FastAPI();app.include_router(make_equipment_workspace_router(engine,simulation=True))
    with TestClient(app) as c:return c.get(path,headers=h)

def item(r,set_id):
    assert r.status_code==200,r.text
    return next(s for s in r.json()['items'] if s['id']==set_id)

def test_permissions_and_lifecycle(lab):
    e,c,keys,it,supervisor,field=lab
    s=item(read(e,it),'c');assert s['can_register'] and s['devices']==[]
    row=register(c,keys,it)
    d=item(read(e,it),'c')['devices'][0];assert d['can_revoke'] and not d['can_approve'] and not d['can_measure']
    d=item(read(e,supervisor),'c')['devices'][0];assert d['can_approve'] and not d['can_revoke']
    assert decision(c,row,supervisor).status_code==200
    d=item(read(e,field),'c')['devices'][0];assert d['can_measure'] and not d['can_approve'] and d['digest'] is None
    assert decision(c,row,it,'revoke-test').status_code==200
    d=item(read(e,supervisor),'c')['devices'][0];assert d['status']=='REVOKED' and not d['can_approve']
    historical=item(read(e,field),'c')['devices'][0]
    assert historical['status']=='REVOKED' and historical['can_measure'] and not historical['can_approve'] and not historical['can_revoke']

def test_scope_and_revocation(lab):
    e,c,keys,it,supervisor,field=lab
    assert [s['id'] for s in read(e,it).json()['items']]==['c']
    assert read(e,it,BASE.replace('/beat/','/other/')).json()['items']==[]
    assert read(e,headers('it',Role.FOREST_IT,'other')).json()['items']==[]
    assert read(e,headers('it',Role.ADMIN)).status_code==403
    with e.begin() as db:db.execute(text("UPDATE forest_device_admin_grants SET active=false WHERE user_id='it'"))
    assert not item(read(e,it),'c')['can_register']
    with e.begin() as db:db.execute(text("UPDATE forest_asu_set_grants SET active=false WHERE user_id='it'"))
    assert read(e,it).json()['items']==[]

def test_tampered_provision_and_secret_exclusion(lab):
    e,c,keys,it,supervisor,field=lab;row=register(c,keys,it)
    with e.begin() as db:db.execute(text("UPDATE virtual_device_provision_records SET digest='bad' WHERE key_id=:key"),{'key':row['key']})
    r=read(e,supervisor);d=item(r,'c')['devices'][0]
    assert d['status']=='UNVERIFIED' and not d['can_approve'] and d['digest'] is None
    assert row['pub'] not in r.text and r.headers['cache-control']=='no-store'
