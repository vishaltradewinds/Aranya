from datetime import datetime, timedelta, timezone
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.auth import Role
from app.device_health import make_device_health_router, reception_status
from test_asu01_integration import system
from test_set_bound_telemetry import multi, run
from test_device_provisioning import headers

BASE='/api/v1/forest/units/beat/device-health'

@pytest.fixture
def health(multi):
    e,telemetry,_,keys,_,field=multi
    app=FastAPI();app.include_router(make_device_health_router(e,simulation=True))
    with TestClient(app) as c:yield e,telemetry,c,keys,field


def status(c,h):
    r=c.get(BASE,headers=h);assert r.status_code==200,r.text
    assert r.json()['physical_health_verified'] is False
    return {x['key_id']:x for x in r.json()['items']}


def test_receipt_clock_replay_and_scope(health):
    e,t,c,keys,field=health
    assert set(x['status'] for x in status(c,field).values())=={'NO_RECEIPTS'}
    run(t,keys['a'],field,'a')
    before=status(c,field)
    assert {x['status'] for x in before.values() if x['set_id']=='a'}=={'RECENT_RECEIPT'}
    assert {x['status'] for x in before.values() if x['set_id']=='b'}=={'NO_RECEIPTS'}
    run(t,keys['a'],field,'a');assert status(c,field)==before
    with e.begin() as db:db.execute(text("UPDATE virtual_signed_events SET received_at='2020-01-01T00:00:00.000000+00:00' WHERE key_id LIKE 'a-%'"))
    assert {x['status'] for x in status(c,field).values() if x['set_id']=='a'}=={'STALE_RECEIPT'}
    with e.begin() as db:db.execute(text("UPDATE forest_asu_set_grants SET active=false WHERE set_id='a'"))
    assert {x['set_id'] for x in status(c,field).values()}=={'b'}


def test_auth_and_revoked_key(health):
    e,t,c,keys,field=health
    assert c.get(BASE).status_code==401
    assert c.get(BASE,headers=headers('field',Role.ADMIN)).status_code==403
    assert c.get(BASE,headers=headers('field',Role.FOREST_SCIENCE)).status_code==403
    assert status(c,headers('field',Role.FOREST_FIELD,'other'))=={}
    assert c.get(BASE.replace('/beat/','/other/'),headers=field).json()['items']==[]
    run(t,keys['a'],field,'a')
    with e.begin() as db:db.execute(text("UPDATE virtual_device_keys SET active=false WHERE id='a-camera-01'"))
    assert status(c,field)['a-camera-01']['status']=='KEY_INACTIVE'


def test_old_receipts_unstamped(health):
    e,*_=health
    with e.connect() as c:
        assert c.execute(text('SELECT count(*) FROM virtual_signed_events WHERE received_at IS NULL')).scalar_one()==5


@pytest.mark.parametrize('active,last,count,expected',[(False,None,0,'KEY_INACTIVE'),(True,None,0,'NO_RECEIPTS'),(True,None,1,'HISTORICAL_TIME_UNKNOWN'),(True,'bad',1,'TIME_UNKNOWN'),(True,'2026-01-01T00:00:00',1,'TIME_UNKNOWN'),(True,'2027-01-01T00:00:00+00:00',1,'TIME_UNKNOWN')])
def test_status_boundaries(active,last,count,expected):
    assert reception_status(active,last,count,datetime(2026,12,3,tzinfo=timezone.utc))==expected


def test_fresh_boundary():
    now=datetime(2026,12,3,tzinfo=timezone.utc)
    assert reception_status(True,(now-timedelta(seconds=300)).isoformat(),1,now)=='RECENT_RECEIPT'
    assert reception_status(True,(now-timedelta(seconds=301)).isoformat(),1,now)=='STALE_RECEIPT'


def test_continuity_summary_scoped_and_unknown(health):
    e,t,c,keys,field=health
    run(t,keys['a'],field,'a')
    r=c.get(BASE,headers=field)
    assert r.headers['cache-control']=='no-store'
    summary=r.json()['continuity']
    assert summary['visible_device_count']==6
    assert summary['reception_counts']['RECENT_RECEIPT']==3
    assert summary['reception_counts']['NO_RECEIPTS']==3
    assert summary['state']=='RECEPTION_REVIEW_REQUIRED'
    assert not summary['partial_scope']
    for name in ('physical_connectivity','power_supply','battery_charge_percent','edge_queue_depth','maintenance_required'):
        assert summary[name] is None
    assert summary['physical_health_verified'] is False
    assert summary['operational_readiness_verified'] is False
    with e.begin() as db:
        db.execute(text("UPDATE forest_asu_set_grants SET active=false WHERE set_id='b'"))
    scoped=c.get(BASE,headers=field).json()['continuity']
    assert scoped['visible_device_count']==3
    assert scoped['state']=='RECENT_RECEIPTS_IN_VISIBLE_SCOPE'
    assert scoped['reception_counts']['NO_RECEIPTS']==0
    empty=c.get(BASE.replace('/beat/','/other/'),headers=field).json()['continuity']
    assert empty['state']=='NO_VISIBLE_DEVICES'
    assert empty['visible_device_count']==0
    assert empty['operational_readiness_verified'] is False


def test_partial_continuity_never_asserts_global_health():
    from app.device_health import continuity_summary
    summary=continuity_summary([{'status':'RECENT_RECEIPT'}],True)
    assert summary['partial_scope'] is True
    assert summary['state']=='RECENT_RECEIPTS_IN_VISIBLE_SCOPE'
    assert summary['operational_readiness_verified'] is False
