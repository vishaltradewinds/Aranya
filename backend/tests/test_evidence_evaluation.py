import pytest
from app.evidence_evaluation import evaluate, verify
from test_asu01_integration import system
from test_spatial_assessment import lab, get
from test_set_bound_telemetry import multi


def sample():
    return [dict(key_id='k1',sequence=1,device='camera-01',credential_active=True,measurements=[],observation={'review_status':'PENDING_INDEPENDENT_REVIEW'}),
            dict(key_id='k2',sequence=2,device='weather-01',credential_active=False,measurements=[{'quality':'SUSPECT'},{'quality':'INVALID'}],observation=None)]


def test_workers_and_consistency():
    evidence=sample(); r=evaluate(evidence)
    assert r['inventory']['missing_device_roles']==['gas-01']
    assert r['inventory']['inactive_receipt_count']==1
    assert r['quality']['quality_counts']=={'SIMULATED_OK':0,'SUSPECT':1,'INVALID':1}
    assert r['review']['review_state']=='HUMAN_REVIEW_REQUIRED'
    assert r['consistency']=='PASSED' and r['confidence'] is None and not r['operational_incident']
    assert r==evaluate(evidence)


def test_empty_is_not_safe():
    r=evaluate([])
    assert r['quality']['measurement_state']=='NO_NUMERIC_EVIDENCE'
    assert r['review']['review_state']=='NO_INJECTED_CANDIDATE'
    assert r['inventory']['missing_device_roles']==['camera-01','gas-01','weather-01']
    assert r['confidence'] is None


@pytest.mark.parametrize('field,value',[('confidence',0.99),('operational_incident',True),('physical_activation_authorized',True),('source_manifest_sha256','bad'),('quality',{}),('review',{}),('inventory',{})])
def test_independent_verifier_rejects_altered_worker_report(field,value):
    evidence=sample();r=evaluate(evidence);r[field]=value
    with pytest.raises(ValueError):verify(evidence,r)


def test_duplicate_unknown_and_oversized_evidence():
    rows=sample()
    with pytest.raises(ValueError):evaluate(rows+[rows[0]])
    rows[0]['observation']['review_status']='CONFIRMED'
    with pytest.raises(ValueError):evaluate(rows)
    with pytest.raises(ValueError):evaluate([{}]*101)


def test_assessment_api_advisory(lab):
    _,c,h,_=lab;r=get(c,h);assert r.status_code==200,r.text
    x=r.json();a=x['advisory']
    assert a==evaluate(x['evidence'])
    assert a['inventory']['receipt_count']==6
    assert a['inventory']['missing_device_roles']==[]
    assert a['quality']['quality_counts']['SUSPECT']==4
    assert a['review']['review_counts']['PENDING_INDEPENDENT_REVIEW']==3
    assert a['confidence'] is None
