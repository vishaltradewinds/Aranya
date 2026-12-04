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


def test_bounded_worker_trace_is_deterministic():
    from app.evidence_evaluation import ORCHESTRATION, _digest
    report = evaluate(sample())
    assert report['orchestration'] == {
        'version': ORCHESTRATION, 'mode': 'DETERMINISTIC_SIMULATION',
        'completed': ['inventory', 'quality', 'review', 'independent_consistency'],
        'dependencies': {'inventory': [], 'quality': ['inventory'], 'review': ['inventory'],
                         'independent_consistency': ['inventory','quality','review']},
        'worker_output_sha256': {name: _digest(report[name])
                                 for name in ('inventory','quality','review')},
        'external_tools': False, 'human_authority_required': True,
    }


def test_worker_source_mutation_fails_closed(monkeypatch):
    from app import evidence_evaluation as module
    source = sample()
    original = module._inventory
    def mutating_worker(rows):
        result = original(rows)
        rows[0]['device'] = 'gas-01'
        return result
    monkeypatch.setattr(module, '_inventory', mutating_worker)
    with pytest.raises(ValueError, match='no partial result'):
        evaluate(source)
    assert source == sample()


def test_worker_failure_stops_plan(monkeypatch):
    from app import evidence_evaluation as module
    calls = []
    def failed(rows):
        calls.append('quality')
        raise RuntimeError('synthetic failure')
    def forbidden(rows):
        calls.append('review')
        return {}
    monkeypatch.setattr(module, '_quality', failed)
    monkeypatch.setattr(module, '_review', forbidden)
    with pytest.raises(ValueError, match='no partial result'):
        evaluate(sample())
    assert calls == ['quality']


def test_independent_verifier_required(monkeypatch):
    from app import evidence_evaluation as module
    def reject(*args):
        raise ValueError('synthetic verification failure')
    monkeypatch.setattr(module, 'verify', reject)
    with pytest.raises(ValueError, match='no partial result'):
        evaluate(sample())


def test_trace_tampering_is_rejected():
    rows = sample()
    report = evaluate(rows)
    report['orchestration']['human_authority_required'] = False
    with pytest.raises(ValueError):
        verify(rows, report)


@pytest.mark.parametrize('update', [
    {'sequence': True}, {'sequence': 0}, {'sequence': 10001},
    {'key_id': ''}, {'credential_active': 1}, {'measurements': None},
    {'measurements': [{'quality': 'SIMULATED_OK'}] * 33},
    {'untrusted_padding': 'x' * (1024 * 1024)},
    {'untrusted_number': float('nan')},
])
def test_bounded_advisory_rejects_invalid_evidence(update):
    rows = sample()
    rows[0].update(update)
    with pytest.raises(ValueError):
        evaluate(rows)


@pytest.mark.parametrize('plan', [
    (), (('a', ()), ('a', ())), (('a', ('missing',)),),
    (('a', ('a',)),), (('a', ('b',)), ('b', ('a',))),
    (('a', ()), ('b', ('a','a'))),
])
def test_invalid_dependency_graph_rejected(plan):
    from app.evidence_evaluation import _ordered_plan
    with pytest.raises(ValueError):
        _ordered_plan(plan)


def test_dependency_resolution_not_declaration_order():
    from app.evidence_evaluation import _ordered_plan
    assert _ordered_plan((('verify', ('b',)), ('b', ('a',)), ('a', ()))) == ('a','b','verify')


def test_inventory_failure_blocks_all_dependents(monkeypatch):
    from app import evidence_evaluation as module
    calls=[]
    def fail(rows):
        calls.append('inventory')
        raise ValueError('failed')
    def dependent(rows):
        calls.append('dependent')
        return {}
    monkeypatch.setattr(module,'_inventory',fail)
    monkeypatch.setattr(module,'_quality',dependent)
    monkeypatch.setattr(module,'_review',dependent)
    with pytest.raises(ValueError,match='no partial result'):
        evaluate(sample())
    assert calls==['inventory']


@pytest.mark.parametrize('change', ['digest','dependency','order','numeric_type'])
def test_verifier_rejects_dependency_trace_and_type_tampering(change):
    rows=sample(); report=evaluate(rows)
    if change=='digest':
        report['orchestration']['worker_output_sha256']['quality']='0'*64
    elif change=='dependency':
        report['orchestration']['dependencies']['independent_consistency']=[]
    elif change=='order':
        report['orchestration']['completed'].reverse()
    else:
        report['inventory']['inactive_receipt_count']=True
    with pytest.raises(ValueError):
        verify(rows,report)
