import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from app.auth import Principal, Role, issue_token
from app.spatial_workspace import make_spatial_router
from test_asu01_integration import system
from test_set_bound_telemetry import multi, migrate

BASE='/api/v1/forest/units/beat/spatial-workspace'

def auth(user='field',role=Role.FOREST_FIELD,org='org'):
    return {'Authorization':'Bearer '+issue_token(Principal(user,org,role))}

@pytest.fixture
def spatial(multi):
    e,_,_,_,_,_=multi
    migrate(e,'0012_synthetic_spatial')
    with e.begin() as c:
        for sql in ("INSERT INTO forest_spatial_grants VALUES ('org','beat','field',true)",
                    "INSERT INTO forest_synthetic_envelopes VALUES ('org','beat',0,0,100,100,true)",
                    "INSERT INTO forest_synthetic_set_points VALUES ('org','beat','a',25,60,true),('org','beat','b',100,0,true)"):
            c.execute(text(sql))
    app=FastAPI();app.include_router(make_spatial_router(e,simulation=True))
    with TestClient(app) as c:yield e,c


def test_synthetic_grid(spatial):
    _,c=spatial;r=c.get(BASE,headers=auth());assert r.status_code==200,r.text
    data=r.json();assert data['bounds']==dict(xmin=0,ymin=0,xmax=100,ymax=100)
    assert [(s['id'],s['x'],s['y']) for s in data['items']]==[('a',25,60),('b',100,0)]
    assert data['simulated'] and not data['geographic_location_verified'] and not data['physical_activation_authorized']
    assert r.headers['cache-control']=='no-store'


def test_per_set_and_no_inheritance(spatial):
    e,c=spatial
    with e.begin() as db:db.execute(text("UPDATE forest_asu_set_grants SET active=false WHERE set_id='a' AND user_id='field'"))
    assert [s['id'] for s in c.get(BASE,headers=auth()).json()['items']]==['b']
    assert c.get(BASE,headers=auth('reviewer',Role.FOREST_SUPERVISOR)).status_code==404
    assert c.get(BASE.replace('/beat/','/range/'),headers=auth()).status_code==404
    assert c.get(BASE,headers=auth(org='other')).status_code==404


@pytest.mark.parametrize('table',['forest_spatial_grants','forest_context_grants','forest_synthetic_envelopes','forest_units','users'])
def test_revocation(spatial,table):
    e,c=spatial
    with e.begin() as db:db.execute(text('UPDATE '+table+' SET active=false'))
    assert c.get(BASE,headers=auth()).status_code==404


def test_role_and_default_deny(spatial):
    e,c=spatial
    assert c.get(BASE).status_code==401
    assert c.get(BASE,headers=auth(role=Role.ADMIN)).status_code==403
    with e.begin() as db:db.execute(text("UPDATE users SET role='FOREST_IT' WHERE id='field'"))
    assert c.get(BASE,headers=auth()).status_code==404
    assert c.get(BASE,headers=auth(role=Role.FOREST_IT)).status_code==200


def test_outside_envelope_fails_closed(spatial):
    e,c=spatial
    with e.begin() as db:db.execute(text("UPDATE forest_synthetic_set_points SET x=101 WHERE set_id='a'"))
    r=c.get(BASE,headers=auth());assert r.status_code==409 and 'items' not in r.json()


def test_defaults_and_fk(spatial):
    e,c=spatial
    with e.begin() as db:
        db.execute(text("INSERT INTO forest_spatial_grants(organization_id,unit_id,user_id) VALUES ('org','beat','reviewer')"))
        assert db.execute(text("SELECT active FROM forest_spatial_grants WHERE user_id='reviewer'")).scalar_one()==0
    with pytest.raises(IntegrityError):
        with e.begin() as db:db.execute(text("INSERT INTO forest_synthetic_set_points VALUES ('org','beat','missing',1,1,true)"))
    with pytest.raises(IntegrityError):
        with e.begin() as db:db.execute(text("UPDATE forest_synthetic_envelopes SET max_x=0"))
