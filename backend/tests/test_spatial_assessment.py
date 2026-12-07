import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.spatial_assessment import make_spatial_assessment_router
from app.wildfire_review import make_review_router
from app.auth import Principal, Role, issue_token
from app.edge_outbox import Outbox
from app.register_adapter import RegisterSource
from datetime import datetime, timezone
from test_asu01_integration import system
from test_set_bound_telemetry import multi, migrate, run
from test_spatial_workspace import spatial, auth

BASE='/api/v1/forest/units/beat/asu-sets/a/spatial-assessment'
REVIEW='/api/v1/wildfire/units/beat'

@pytest.fixture
def lab(multi,tmp_path):
    e,c,_,keys,_,field=multi
    migrate(e,'0012_synthetic_spatial')
    with e.begin() as db:
        for sql in ("INSERT INTO forest_spatial_grants VALUES ('org','beat','reviewer',true)",
            "INSERT INTO forest_synthetic_envelopes VALUES ('org','beat',0,0,100,100,true)",
            "INSERT INTO forest_synthetic_set_points VALUES ('org','beat','a',25,60,true),('org','beat','b',100,0,true)",
            "UPDATE forest_asu_set_grants SET active=false WHERE set_id='b' AND user_id='reviewer'"):
            db.execute(text(sql))
    run(c,keys['a'],field,'a',run='assessment')
    run(c,keys['b'],field,'b',run='assessment')
    q=Outbox(tmp_path/'queue.sqlite',organization='org',unit='beat',actor='field',set_id='a')
    source=RegisterSource(profile='SYNTHETIC-WX-1',registers=[65524,450,123,12],run='assessment',sequence=6,observed_at=datetime(2026,1,1,tzinfo=timezone.utc),quality='SUSPECT')
    q.stage(run='assessment',keys=keys['a'],source=source)
    def send(path,packet):
        r=c.post(path,json=packet,headers=field); return r.status_code,r.json()
    assert q.drain(send)['delivered']==1
    app=FastAPI();app.include_router(make_spatial_assessment_router(e,simulation=True));app.include_router(make_review_router(e,simulation=True))
    with TestClient(app) as client:yield e,client,auth('reviewer',Role.FOREST_SUPERVISOR),field


def get(c,h,base=BASE,run='assessment'):return c.get(base,headers=h,params={'run':run})


def test_assessment_and_independent_review(lab):
    e,c,h,_=lab;r=get(c,h);assert r.status_code==200,r.text
    x=r.json();assert x['receipt_count']==6 and x['measurement_count']==4 and x['suspect_or_invalid_count']==4 and x['pending_independent_reviews']==3
    assert x['current_set_position']=={'x':25,'y':60} and not x['position_at_event_verified'] and x['confidence'] is None and not x['operational_incident']
    assert x['assessment_state']=='REVIEW_REQUIRED'
    for item in x['evidence']:
        o=item['observation']
        if o:
            r=c.post(REVIEW+'/observations/'+o['observation_id']+'/review',headers=h,json={'decision':'DISMISSED','reason':'Synthetic test','source_digest':o['source_digest']});assert r.status_code==201,r.text
    x=get(c,h).json();assert x['pending_independent_reviews']==0 and x['assessment_state']=='SYNTHETIC_SIGNALS_REVIEWED'
    assert not x['operational_incident']


def test_empty_and_scope(lab):
    _,c,h,field=lab
    assert get(c,h,run='absent').json()['assessment_state']=='NO_CANDIDATE_EVIDENCE'
    assert get(c,h,BASE.replace('/a/','/b/')).status_code==404
    assert get(c,field).status_code==403
    assert get(c,auth('reviewer',Role.FOREST_SUPERVISOR,'other')).status_code==404
    assert get(c,{}).status_code==401

@pytest.mark.parametrize('table',['forest_review_grants','forest_spatial_grants','forest_asu_set_grants'])
def test_revoked_scope(lab,table):
    e,c,h,_=lab
    with e.begin() as db:db.execute(text('UPDATE '+table+" SET active=false WHERE user_id='reviewer'"))
    assert get(c,h).status_code==404

@pytest.mark.parametrize('sql',[
    "UPDATE virtual_signed_events SET payload_sha256='bad' WHERE key_id='a-camera-01' AND run='assessment'",
    "UPDATE wildfire_observations SET note='altered' WHERE id IN (SELECT observation_id FROM virtual_signed_events WHERE key_id='a-camera-01' AND run='assessment')",
    "UPDATE virtual_device_provision_records SET digest='bad' WHERE key_id='a-weather-01'",
    "UPDATE forest_synthetic_set_points SET x=101 WHERE set_id='a'",
])
def test_integrity(lab,sql):
    e,c,h,_=lab
    with e.begin() as db: db.execute(text(sql))
    r=get(c,h);assert r.status_code==409 and 'evidence' not in r.json()


def test_modified_review_digest(lab):
    e,c,h,_=lab
    observation=next(x['observation'] for x in get(c,h).json()['evidence'] if x['observation'])
    r=c.post(REVIEW+'/observations/'+observation['observation_id']+'/review',headers=h,json={'decision':'DISMISSED','reason':'Synthetic test','source_digest':observation['source_digest']})
    assert r.status_code==201
    with e.begin() as db: db.execute(text("UPDATE wildfire_review_decisions SET source_digest='changed' WHERE observation_id=:id"),{'id':observation['observation_id']})
    assert get(c,h).status_code==409


def test_oversized_batch_no_partial_assessment(lab):
    e,c,h,_=lab
    # Inject deliberately unverified rows solely to exercise the cardinality gate.
    with e.begin() as db:
        for seq in range(100,200):
            db.execute(text('''INSERT INTO virtual_signed_events(key_id,run,sequence,payload_hex,signature_hex,payload_sha256)
                VALUES ('a-camera-01','assessment',:seq,'00','00','bad')'''),{'seq':seq})
    r=get(c,h);assert r.status_code==409 and 'limit exceeded' in r.json()['detail'] and 'evidence' not in r.json()


def test_scientific_inputs_use_verified_assessment(lab):
    _,c,h,_=lab
    x=get(c,h).json()
    result=x['scientific_inputs']
    assert result['source_manifest_sha256']==x['advisory']['source_manifest_sha256']
    assert result['method_status']=='HOLD_NO_APPROVED_METHOD'
    assert result['method_reference'] is None and result['danger_score'] is None
    assert not result['physical_calibration_verified']
    assert not result['scientific_validation_verified']
    assert not result['operational_incident'] and not result['physical_activation_authorized']
    assert sum(m['suspect'] for m in result['channels'].values())==4
    assert sum(m['usable_synthetic'] for m in result['channels'].values())==0
    assert result['channels']['air_temperature']['state']=='QUALITY_OR_CREDENTIAL_REVIEW_REQUIRED'
    assert result['channels']['pm2_5']['state']=='NO_EVIDENCE'
    absent=get(c,h,run='absent').json()['scientific_inputs']
    assert all(v['state']=='NO_EVIDENCE' for v in absent['channels'].values())
    assert absent['danger_score'] is None


def test_scientific_input_inventory_quality_and_binding():
    from app.sensor_measurement import scientific_input_inventory
    m=dict(channel='air_temperature',unit='Cel',value=31.2,uncertainty=0.4,
           calibration_ref='SYNTHETIC-WX',quality='SIMULATED_OK')
    row=dict(key_id='wx',sequence=1,device='weather-01',credential_active=True,
             measurements=[m])
    rows=[row,{**row,'sequence':2,'credential_active':False},
          {**row,'sequence':3,'measurements':[{**m,'quality':'INVALID'}]}]
    result=scientific_input_inventory(rows)['channels']['air_temperature']
    assert result=={'unit':'Cel','usable_synthetic':1,'suspect':0,'invalid':1,
                    'inactive_credential':1,'state':'SYNTHETIC_INPUT_AVAILABLE'}
    for invalid in ([row,row],[{**row,'device':'gas-01'}],
                    [{**row,'measurements':[m,m]}],
                    [{**row,'credential_active':1}],
                    [{**row,'measurements':[{**m,'unit':'F'}]}],
                    [row]*101):
        with pytest.raises(ValueError):
            scientific_input_inventory(invalid)


def temporal_row(key,sequence,device,stamp='2026-01-01T00:00:00+00:00',active=True,
                 review='PENDING_INDEPENDENT_REVIEW',signal=True):
    return dict(key_id=key,sequence=sequence,device=device,observed_at=stamp,
                credential_active=active,measurements=[],
                observation=dict(observation_id=key+'-'+str(sequence),kind='SMOKE',
                                 review_status=review) if signal else None)

def test_temporal_review_pairs_are_context_only():
    from app.sensor_measurement import temporal_review_context
    rows=[temporal_row('a',1,'camera-01'),
          temporal_row('b',1,'gas-01','2026-01-01T05:35:00+05:30'),
          temporal_row('c',1,'camera-01','2026-01-01T00:00:00Z'),
          temporal_row('d',1,'weather-01','2026-01-01T00:05:01Z'),
          temporal_row('e',1,'gas-01',active=False),
          temporal_row('f',1,'gas-01',review='DISMISSED'),
          temporal_row('g',1,'weather-01',signal=False)]
    x=temporal_review_context(rows)
    assert x==temporal_review_context(list(reversed(rows)))
    assert x['eligible_observation_count']==4
    assert x['excluded_counts']=={'no_signal':1,'inactive_credential':1,'dismissed':1}
    assert x['pair_count']==3
    assert {tuple(p['observation_ids']) for p in x['pairs']}=={('a-1','b-1'),('b-1','c-1'),('b-1','d-1')}
    assert x['danger_score'] is None
    assert all(x[k] is False for k in ('acquisition_independence_verified','position_at_event_verified',
        'scientific_validation_verified','operational_incident','physical_activation_authorized'))

@pytest.mark.parametrize('mutation',['duplicate','timezone','role','review','bool','oversize','observation-duplicate'])
def test_temporal_review_rejects_invalid_evidence(mutation):
    from app.sensor_measurement import temporal_review_context
    row=temporal_row('a',1,'camera-01')
    other=temporal_row('b',1,'gas-01')
    rows=[row,other]
    if mutation=='duplicate': rows=[row,row]
    elif mutation=='timezone': other['observed_at']='2026-01-01T00:00:00'
    elif mutation=='role': other['device']='unknown'
    elif mutation=='review': other['observation']['review_status']='CONFIRMED'
    elif mutation=='bool': other['credential_active']=1
    elif mutation=='oversize': rows=[row]*101
    elif mutation=='observation-duplicate': other['observation']['observation_id']=row['observation']['observation_id']
    with pytest.raises(ValueError): temporal_review_context(rows)

def test_temporal_review_bounded_details_and_empty():
    from app.sensor_measurement import temporal_review_context
    rows=[temporal_row('a',i,'camera-01') for i in range(1,51)]
    rows.extend(temporal_row('b',i,'gas-01') for i in range(1,51))
    x=temporal_review_context(rows)
    assert x['pair_count']==2500 and len(x['pairs'])==100 and x['pair_details_truncated']
    x=temporal_review_context([])
    assert x['pair_count']==0 and x['pairs']==[] and not x['pair_details_truncated']

def test_temporal_review_uses_existing_scoped_projection(lab):
    from app.sensor_measurement import temporal_review_context
    _,c,h,_=lab
    response=get(c,h)
    assert response.status_code==200
    x=response.json()
    assert x['scientific_inputs']['temporal_review']==temporal_review_context(x['evidence'])
    assert x['scientific_inputs']['method_status']=='HOLD_NO_APPROVED_METHOD'
    assert get(c,h,run='absent').json()['scientific_inputs']['temporal_review']['pair_count']==0
