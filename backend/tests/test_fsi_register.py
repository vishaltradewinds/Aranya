import base64
from hashlib import sha256
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from test_asu01_integration import system
from test_set_bound_telemetry import multi, migrate
from test_spatial_assessment import lab, BASE
from test_spatial_workspace import auth
from app.auth import Role
from test_fsi_adapter import fixture,row


@pytest.fixture
def register(lab):
    e,c,h,field=lab
    migrate(e,'0013_evidence_guards')
    migrate(e,'0014_satellite_fixtures')
    with e.begin() as db:
        db.execute(text("INSERT INTO forest_fsi_grants VALUES ('org','beat','a','reviewer',true,true)"))
    return e,c,h,field


def packet(raw):
    return {'source_base64':base64.b64encode(raw).decode('ascii')}


def upload(c,h,raw,base=BASE):
    return c.post(base+'/satellite-fixtures',headers=h,json=packet(raw))


def assess(c,h,sha,base=BASE):
    return c.get(base,headers=h,params={'run':'assessment','fixture_sha256':sha,'radius':0,'window_seconds':86400})


def test_persistent_comparison_and_replay(register):
    e,c,h,_=register; raw=fixture(row()); checksum=sha256(raw).hexdigest()
    a=upload(c,h,raw); assert a.status_code==201,a.text
    b=upload(c,h,raw); assert b.status_code==200 and b.json()==a.json()
    assert a.json()['fixture_sha256']==checksum and a.headers['cache-control']=='no-store'
    r=assess(c,h,checksum); assert r.status_code==200,r.text
    report=r.json()['satellite_comparison']
    assert len(report['candidates'])==1 and len(report['candidates'][0]['links'])==3
    assert report['fixture_sha256']==checksum and report['confidence'] is None
    assert not report['official_source_verified'] and not report['operational_incident'] and not report['feedback_sent']
    with e.connect() as db:
        assert db.execute(text('SELECT source_bytes FROM forest_satellite_fixtures')).scalar_one()==raw
        assert db.execute(text('SELECT count(*) FROM forest_satellite_fixtures')).scalar_one()==1


def test_scope_and_permissions(register):
    e,c,h,field=register; raw=fixture(row()); checksum=sha256(raw).hexdigest()
    assert upload(c,field,raw).status_code==403
    assert upload(c,{},raw).status_code==401
    assert upload(c,auth('reviewer',Role.FOREST_SUPERVISOR,'other'),raw).status_code==404
    assert upload(c,h,raw,BASE.replace('/a/','/b/')).status_code==404
    assert upload(c,h,raw).status_code==201
    with e.begin() as db:db.execute(text('UPDATE forest_fsi_grants SET can_import=false'))
    assert upload(c,h,raw).status_code==404
    assert assess(c,h,checksum).status_code==200
    with e.begin() as db:db.execute(text('UPDATE forest_fsi_grants SET can_read=false'))
    assert assess(c,h,checksum).status_code==404
    assert c.get(BASE,headers=h,params={'run':'assessment'}).status_code==200


@pytest.mark.parametrize('raw',[b'bad',fixture(row(x='101')),fixture(row(sim='false'))])
def test_invalid_upload(register,raw):
    e,c,h,_=register
    assert upload(c,h,raw).status_code==422
    with e.connect() as db:assert db.execute(text('SELECT count(*) FROM forest_satellite_fixtures')).scalar_one()==0


def test_missing_and_protected_source(register):
    e,c,h,_=register;raw=fixture(row());checksum=sha256(raw).hexdigest()
    assert assess(c,h,checksum).status_code==404
    assert upload(c,h,raw).status_code==201
    for sql in ('DELETE FROM forest_satellite_fixtures','UPDATE forest_satellite_fixtures SET alert_count=2'):
        with pytest.raises(IntegrityError):
            with e.begin() as db:db.execute(text(sql))
    with e.begin() as db:db.execute(text('UPDATE forest_synthetic_envelopes SET max_x=24'))
    assert assess(c,h,checksum).status_code==409


def test_current_authority_rechecked(register):
    e,c,h,_=register;raw=fixture(row());checksum=sha256(raw).hexdigest()
    assert upload(c,h,raw).status_code==201
    with e.begin() as db:db.execute(text("UPDATE forest_review_grants SET active=false WHERE user_id='reviewer'"))
    assert assess(c,h,checksum).status_code==404
    assert upload(c,h,raw).status_code==404


def test_location_review_from_canonical_stored_source(register):
    e,c,h,_=register
    raw=fixture(row('SYN-a'),row('SYN-b',time='2026-01-01T05:30:00+05:30'),row('SYN-edge',x='0'))
    checksum=sha256(raw).hexdigest()
    assert upload(c,h,raw).status_code==201
    r=assess(c,h,checksum)
    assert r.status_code==200,r.text
    report=r.json()['satellite_comparison']['location_review']
    assert report['fixture_sha256']==checksum and report['coincident_alert_id_groups']==[['SYN-a','SYN-b']]
    assert report['boundary_alert_ids']==['SYN-edge'] and report['source_records_removed']==0
    with e.connect() as db:
        assert db.execute(text('SELECT source_bytes FROM forest_satellite_fixtures')).scalar_one()==raw
    with e.begin() as db:
        db.execute(text('UPDATE forest_fsi_grants SET can_read=false'))
    assert assess(c,h,checksum).status_code==404
