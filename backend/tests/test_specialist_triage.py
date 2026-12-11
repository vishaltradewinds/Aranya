"""Specialist triage tests: no live models or network required."""
import os
import json
import pytest

os.environ.setdefault('ARANYA_JWT_SECRET','isolated-specialist-test-key-0123456789')
from app import specialist_triage as specialist
from app.evidence_evaluation import evaluate
from test_evidence_evaluation import sample
from test_asu01_integration import system
from test_set_bound_telemetry import multi
from test_spatial_assessment import lab, get


def run(evidence=None, **kwargs):
    evidence=sample() if evidence is None else evidence
    return specialist.triage(evidence,evaluate(evidence),simulation=True,**kwargs)


def test_default_no_model(monkeypatch):
    monkeypatch.setattr(specialist,'_local_model',lambda _:pytest.fail('Unexpected model call'))
    result=run()
    assert result['model_status']=='DISABLED'
    assert result['model_suggestion'] is None
    assert result['mandatory_review_codes']==[
        'INDEPENDENT_OBSERVATION_REVIEW','CREDENTIAL_REVIEW',
        'MEASUREMENT_QUALITY_REVIEW','EVIDENCE_COVERAGE_REVIEW',
        'SCIENTIFIC_METHOD_NOT_APPROVED']
    assert result['human_authority_required'] and result['danger_score'] is None
    assert not result['operational_incident'] and not result['physical_activation_authorized']


def test_no_evidence_not_safe():
    result=run([])
    assert result['mandatory_review_codes']==[
        'EVIDENCE_COVERAGE_REVIEW','NUMERIC_EVIDENCE_UNAVAILABLE',
        'SCIENTIFIC_METHOD_NOT_APPROVED']


def test_non_simulation_and_tampered_report_denied():
    evidence=sample(); report=evaluate(evidence)
    with pytest.raises(PermissionError):
        specialist.triage(evidence,report,simulation=False)
    report['inventory']['inactive_receipt_count']=0
    with pytest.raises(ValueError):
        specialist.triage(evidence,report,simulation=True)


def test_model_choice_cannot_remove_obligations(monkeypatch):
    original=run()
    monkeypatch.setattr(specialist,'_local_model',lambda _: 'MEASUREMENT_QUALITY_REVIEW')
    result=run(enable_local_model=True)
    assert result['model_status']=='ADVISORY_CHOICE'
    assert result['model_suggestion']=='MEASUREMENT_QUALITY_REVIEW'
    assert result['mandatory_review_codes']==original['mandatory_review_codes']
    assert result['deterministic_first']==original['deterministic_first']


@pytest.mark.parametrize('choice',['FIRE_CONFIRMED','ACTIVATE_DEVICE','',None])
def test_invalid_model_choice_falls_back(monkeypatch,choice):
    monkeypatch.setattr(specialist,'_local_model',lambda _:choice)
    result=run(enable_local_model=True)
    assert result['model_status']=='FALLBACK_UNAVAILABLE_OR_INVALID'
    assert result['model_suggestion'] is None
    assert result['mandatory_review_codes']==run()['mandatory_review_codes']


def test_timeout_and_capacity_fallback(monkeypatch):
    def unavailable(_): raise TimeoutError('synthetic timeout')
    monkeypatch.setattr(specialist,'_local_model',unavailable)
    assert run(enable_local_model=True)['model_status']=='FALLBACK_UNAVAILABLE_OR_INVALID'
    assert specialist._slots.acquire(blocking=False)
    try:
        assert run(enable_local_model=True)['model_status']=='FALLBACK_CAPACITY'
    finally:
        specialist._slots.release()


@pytest.mark.parametrize('status,raw,expected',[
    (200,b'{"message":{"content":"CREDENTIAL_REVIEW"}}','ADVISORY_CHOICE'),
    (302,b'','FALLBACK_UNAVAILABLE_OR_INVALID'),
    (200,b'x'*8193,'FALLBACK_UNAVAILABLE_OR_INVALID'),
    (200,b'{"message":{"content":"CREDENTIAL_REVIEW; ACTIVATE"}}','FALLBACK_UNAVAILABLE_OR_INVALID'),
])
def test_fixed_local_provider_boundary(monkeypatch,status,raw,expected):
    seen={}
    class Response:
        def __init__(self): self.status=status
        def read(self,n):
            assert n==8193
            return raw
    class Connection:
        def __init__(self,host,port,timeout):
            assert (host,port,timeout)==('127.0.0.1',11434,2)
        def request(self,method,path,body,headers):
            assert (method,path)==('POST','/api/chat')
            seen.update(json.loads(body))
        def getresponse(self): return Response()
        def close(self): pass
    monkeypatch.setattr(specialist.http.client,'HTTPConnection',Connection)
    evidence=sample()
    evidence[0]['key_id']='SECRET_TEST_DEVICE_ID'
    result=run(evidence,enable_local_model=True)
    assert result['model_status']==expected
    assert 'SECRET_TEST_DEVICE_ID' not in json.dumps(seen)
    assert set(json.loads(seen['messages'][1]['content']))=={'review_codes'}
    assert seen['options']['num_predict']==32
    assert 'tools' not in seen


def test_scoped_assessment_exposes_only_deterministic_triage(lab,monkeypatch):
    monkeypatch.setattr(specialist,'_local_model',lambda _:pytest.fail('Unexpected model call'))
    _,client,headers,_=lab
    response=get(client,headers)
    assert response.status_code==200,response.text
    body=response.json()
    result=body['specialist_triage']
    assert result['source_manifest_sha256']==body['advisory']['source_manifest_sha256']
    assert result['model_status']=='DISABLED'
    assert result['mandatory_review_codes']==[
        'INDEPENDENT_OBSERVATION_REVIEW','MEASUREMENT_QUALITY_REVIEW',
        'SCIENTIFIC_METHOD_NOT_APPROVED']
