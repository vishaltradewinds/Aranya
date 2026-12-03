from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool
import pytest
from app.auth import Principal, Role, current_forest_principal
from app.deployment_dossier import make_dossier_router

BASE='/api/v1/forest/units/beat/dossiers'
PAYLOAD=dict(request_key='one',virtual_site='VIRTUAL-DEMO',purpose='fire monitoring',virtual_sets=1)

@pytest.fixture
def lab():
    import importlib.util
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    path=root/'alembic/versions/0006_deployment_dossier.py'
    spec=importlib.util.spec_from_file_location('dossier_migration',path)
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    e=create_engine('sqlite://',poolclass=StaticPool,connect_args={'check_same_thread':False})
    @event.listens_for(e,'connect')
    def fk(dbapi, _):
        dbapi.execute('PRAGMA foreign_keys=ON')
    with e.begin() as c:
        for stmt in ["CREATE TABLE organizations(id TEXT PRIMARY KEY,org_type TEXT)",
          "CREATE TABLE users(id TEXT PRIMARY KEY,organization_id TEXT,role TEXT,active BOOLEAN)",
          "CREATE TABLE forest_units(organization_id TEXT,id TEXT,active BOOLEAN,PRIMARY KEY(organization_id,id))",
          "CREATE TABLE forest_context_grants(organization_id TEXT,unit_id TEXT,user_id TEXT,active BOOLEAN,PRIMARY KEY(organization_id,unit_id,user_id))",
          "INSERT INTO organizations VALUES ('org','FOREST_DEPARTMENT'),('other','FOREST_DEPARTMENT')",
          "INSERT INTO users VALUES ('alice','org','FOREST_FIELD',true),('bob','org','FOREST_FIELD',true),('eve','other','FOREST_FIELD',true)",
          "INSERT INTO forest_units VALUES ('org','beat',true),('other','beat',true)",
          "INSERT INTO forest_context_grants VALUES ('org','beat','alice',true),('org','beat','bob',true),('other','beat','eve',true)"]:
            c.execute(text(stmt))
        with Operations.context(MigrationContext.configure(c)):
            m.upgrade()
        c.execute(text("INSERT INTO forest_dossier_grants VALUES ('org','beat','alice',true),('org','beat','bob',true),('other','beat','eve',true)"))
    app=FastAPI(); app.include_router(make_dossier_router(e,simulation=True))
    app.dependency_overrides[current_forest_principal]=lambda:Principal('alice','org',Role.FOREST_FIELD)
    yield e,app,TestClient(app)
    e.dispose()


def create(c):
    r=c.post(BASE,json=PAYLOAD); assert r.status_code==201,r.text
    return r.json()


def test_create_list_and_review(lab):
    _,_,c=lab; d=create(c)
    assert d['phase']=='DRAFT' and not d['physical_activation_authorized']
    assert c.get(BASE).json()['items']==[d]
    url=BASE+'/'+d['id']+'/request-review'
    r=c.post(url,json={'digest':d['digest']}); assert r.status_code==200,r.text
    assert r.json()['review_requested'] and r.json()['phase']=='DRAFT'
    assert not r.json()['physical_activation_authorized']
    assert c.post(url,json={'digest':d['digest']}).json()==r.json()


def test_replay_conflict(lab):
    _,_,c=lab; d=create(c)
    r=c.post(BASE,json=PAYLOAD); assert r.status_code==200 and r.json()==d
    assert c.post(BASE,json={**PAYLOAD,'virtual_sets':2}).status_code==409

@pytest.mark.parametrize('user,org',[('bob','org'),('eve','other')])
def test_scope(lab,user,org):
    _,app,c=lab; d=create(c)
    app.dependency_overrides[current_forest_principal]=lambda:Principal(user,org,Role.FOREST_FIELD)
    assert c.get(BASE).json()['items']==[]
    assert c.post(BASE+'/'+d['id']+'/request-review',json={'digest':d['digest']}).status_code==404

@pytest.mark.parametrize('table',['forest_dossier_grants','forest_context_grants','users','forest_units'])
def test_revocation(lab,table):
    e,_,c=lab; d=create(c)
    with e.begin() as db: db.execute(text('UPDATE '+table+' SET active=false'))
    assert c.get(BASE).status_code==404
    assert c.post(BASE+'/'+d['id']+'/request-review',json={'digest':d['digest']}).status_code==404


def test_digest_and_tampering(lab):
    e,_,c=lab; d=create(c); url=BASE+'/'+d['id']+'/request-review'
    assert c.post(url,json={'digest':'a'*64}).status_code==409
    with e.begin() as db: db.execute(text("UPDATE forest_deployment_dossiers SET payload='{}'"))
    assert c.get(BASE).status_code==409
    assert c.post(url,json={'digest':d['digest']}).status_code==409

@pytest.mark.parametrize('extra',[{'virtual_site':'REAL'},{'virtual_sets':True},{'phase':'APPROVED_FOR_DEFINED_WORK'},{'organization':'other'}])
def test_validation(lab,extra):
    _,_,c=lab; assert c.post(BASE,json={**PAYLOAD,**extra}).status_code==422


def test_disabled(lab):
    e,_,_=lab; app=FastAPI(); app.include_router(make_dossier_router(e,simulation=False))
    app.dependency_overrides[current_forest_principal]=lambda:Principal('alice','org',Role.FOREST_FIELD)
    assert TestClient(app).post(BASE,json=PAYLOAD).status_code==403


def engineering_payload():
    from app.design_snapshot import input_digest
    from app.hierarchy_bom import SiteDesign
    from test_site_design import inputs
    design=inputs()
    return {**PAYLOAD,'virtual_site':design['site_reference'],'engineering_input':design,
        'engineering_input_sha256':input_digest(SiteDesign.model_validate(design),'org','beat','alice')}


def test_engineering_snapshot_replay_and_export(lab):
    e,_,c=lab
    payload=engineering_payload()
    r=c.post(BASE,json=payload);assert r.status_code==201,r.text
    d=r.json();design=d['payload']['engineering']
    assert design['result']['battery_rated_ah']==125
    assert design['equipment_qualification']=='HOLD_UNVERIFIED'
    assert c.post(BASE,json=payload).status_code==200
    exported=c.get(BASE+'/'+d['id']+'/engineering-export')
    assert exported.status_code==200,exported.text
    assert exported.headers['cache-control']=='no-store'
    assert exported.json()['engineering']==design
    assert exported.json()['dossier_sha256']==d['digest']
    assert exported.json()['procurement_authorized_inr']==0
    assert exported.json()['physical_activation_authorized'] is False
    assert c.post(BASE+'/'+d['id']+'/request-review',json={'digest':d['digest']}).status_code==200
    with e.connect() as db:assert db.execute(text('SELECT count(*) FROM forest_deployment_dossiers')).scalar_one()==1


@pytest.mark.parametrize('mutation',['digest','changed_input','site','missing_digest','forged_output'])
def test_engineering_rejects_unacknowledged_or_forged_design(lab,mutation):
    e,_,c=lab;payload=engineering_payload()
    if mutation=='digest':payload['engineering_input_sha256']='0'*64
    elif mutation=='changed_input':payload['engineering_input']['installation_inr']=600.0
    elif mutation=='site':payload['virtual_site']='VIRTUAL-OTHER'
    elif mutation=='missing_digest':del payload['engineering_input_sha256']
    else:payload['engineering']={'result':{'procurement_authorized_inr':1}}
    assert c.post(BASE,json=payload).status_code==(409 if mutation in ('digest','changed_input') else 422)
    with e.connect() as db:assert db.execute(text('SELECT count(*) FROM forest_deployment_dossiers')).scalar_one()==0


def test_engineering_export_scope_and_revocation(lab):
    e,app,c=lab
    d=c.post(BASE,json=engineering_payload()).json();url=BASE+'/'+d['id']+'/engineering-export'
    app.dependency_overrides[current_forest_principal]=lambda:Principal('bob','org',Role.FOREST_FIELD)
    assert c.get(url).status_code==404
    app.dependency_overrides[current_forest_principal]=lambda:Principal('eve','other',Role.FOREST_FIELD)
    assert c.get(url).status_code==404
    app.dependency_overrides[current_forest_principal]=lambda:Principal('alice','org',Role.FOREST_FIELD)
    with e.begin() as db:db.execute(text('UPDATE forest_dossier_grants SET active=false'))
    assert c.get(url).status_code==404


def test_export_rejects_changed_calculation_even_with_recomputed_outer_digest(lab):
    import json,hashlib
    e,_,c=lab
    d=c.post(BASE,json=engineering_payload()).json()
    body=d['payload'];body['engineering']['result']['battery_rated_ah']=999
    raw=json.dumps(body,sort_keys=True,separators=(',',':'),ensure_ascii=True)
    with e.begin() as db:
        db.execute(text('UPDATE forest_deployment_dossiers SET payload=:p,digest=:d'),dict(p=raw,d=hashlib.sha256(raw.encode()).hexdigest()))
    assert c.get(BASE+'/'+d['id']+'/engineering-export').status_code==409


def test_legacy_dossier_export_not_found(lab):
    _,_,c=lab;d=create(c)
    assert 'engineering' not in d['payload']
    assert c.get(BASE+'/'+d['id']+'/engineering-export').status_code==404


def qualification_payload():
    data=engineering_payload()
    data['qualification_input']={'basis':'SYNTHETIC_SCENARIO','candidates':[
        {'function':'EQ01','manufacturer':'Synthetic OEM','model':'VIRTUAL-CAMERA','sku':'FIXTURE-01',
         'firmware':'fixture-v1','quantity':1,'acquisition':'NEW_CANDIDATE',
         'interface_profile':'SYNTHETIC-READ-ONLY','evidence':[
             {'kind':'MANUAL','reference':'fixture://manual','revision':'1','source_date':'2026-12-03',
              'document_sha256':'a'*64}]}
    ]}
    return data


def test_oem_declaration_reconciles_and_exports(lab):
    _,_,c=lab;payload=qualification_payload()
    r=c.post(BASE,json=payload);assert r.status_code==201,r.text
    d=r.json();q=d['payload']['qualification']
    assert q['contract']=='ARANYA-ASU-OEM-EVIDENCE/1'
    assert q['engineering_input_sha256']==d['payload']['engineering']['input_sha256']
    assert q['coverage'][0]==dict(function='EQ01',required=2,declared_existing=0,declared_new=1,unallocated=1)
    assert len(q['coverage'])==14
    assert q['qualification_status']=='HOLD_UNVERIFIED'
    for key in ('document_bytes_verified','certifications_verified','commercial_terms_verified','physical_acceptance_verified','physical_activation_authorized'):
        assert q[key] is False
    assert q['procurement_authorized_inr']==0
    assert c.post(BASE,json=payload).status_code==200
    assert c.get(BASE+'/'+d['id']+'/engineering-export').json()['qualification']==q
    payload['qualification_input']['candidates'][0]['firmware']='fixture-v2'
    assert c.post(BASE,json=payload).status_code==409


@pytest.mark.parametrize('mutation',['quantity','zero_function','duplicate_candidate','applicability','invalid_date',
    'forged_certificate','forged_approval','missing_design','duplicate_evidence','bad_hash'])
def test_oem_declaration_rejects_invalid_claims(lab,mutation):
    e,_,c=lab;payload=qualification_payload()
    q=payload['qualification_input'];candidate=q['candidates'][0]
    if mutation=='quantity':candidate['quantity']=2
    elif mutation=='zero_function':candidate['function']='EQ02'
    elif mutation=='duplicate_candidate':q['candidates'].append(candidate.copy())
    elif mutation=='applicability':candidate['certification_applicability']='DECLARED_APPLICABLE'
    elif mutation=='invalid_date':candidate['evidence'][0]['source_date']='2026-02-30'
    elif mutation=='forged_certificate':candidate['certifications_verified']=True
    elif mutation=='forged_approval':q['physical_activation_authorized']=True
    elif mutation=='missing_design':
        del payload['engineering_input'];del payload['engineering_input_sha256']
    elif mutation=='duplicate_evidence':candidate['evidence'].append(candidate['evidence'][0].copy())
    else:candidate['evidence'][0]['document_sha256']='not-a-digest'
    assert c.post(BASE,json=payload).status_code==422
    with e.connect() as db:assert db.execute(text('SELECT count(*) FROM forest_deployment_dossiers')).scalar_one()==0


def test_oem_export_rejects_rehashed_outer_envelope(lab):
    import json,hashlib
    e,_,c=lab
    d=c.post(BASE,json=qualification_payload()).json()
    body=d['payload'];body['qualification']['certifications_verified']=True
    raw=json.dumps(body,sort_keys=True,separators=(',',':'),ensure_ascii=True)
    with e.begin() as db:
        db.execute(text('UPDATE forest_deployment_dossiers SET payload=:p,digest=:d'),
            dict(p=raw,d=hashlib.sha256(raw.encode()).hexdigest()))
    assert c.get(BASE+'/'+d['id']+'/engineering-export').status_code==409


def test_existing_engineering_export_unchanged(lab):
    _,_,c=lab
    d=c.post(BASE,json=engineering_payload()).json()
    assert 'qualification' not in d['payload']
    assert 'qualification' not in c.get(BASE+'/'+d['id']+'/engineering-export').json()


def diagnostic_payload():
    from app.onvif_camera_profile import PROFILE
    payload=qualification_payload()
    candidate=payload['qualification_input']['candidates'][0]
    candidate.update(manufacturer='Axis',model='AXIS Q1952-E',interface_profile=PROFILE)
    payload['diagnostic_candidate_indices']=[0]
    return payload


def test_diagnostics_bound_to_candidate_and_export(lab):
    from app.oem_interoperability import digest
    _,_,c=lab;payload=diagnostic_payload()
    r=c.post(BASE,json=payload);assert r.status_code==201,r.text
    d=r.json();body=d['payload'];q=body['qualification'];diag=body['diagnostics']
    assert diag['qualification_sha256']==q['declaration_sha256']
    assert diag['engineering_input_sha256']==body['engineering']['input_sha256']
    assert diag['candidate_links'][0]['candidate_sha256']==digest(q['declaration']['candidates'][0])
    assert diag['physical_units_tested']==0 and diag['actual_candidate_capture'] is False
    assert diag['manifest']['results'][0]['diagnostic_status']=='FIXTURE_DECODED'
    assert diag['manifest']['review_required'] is True
    assert diag['diagnostics_sha256']==digest({k:v for k,v in diag.items() if k!='diagnostics_sha256'})
    assert c.post(BASE,json=payload).status_code==200
    assert c.get(BASE+'/'+d['id']+'/engineering-export').json()['diagnostics']==diag


@pytest.mark.parametrize('mutation',['wrong_model','wrong_profile','unverified_basis','duplicate','out_of_range','bool','no_qualification','forged_result'])
def test_diagnostic_selection_rejects_invalid_inputs(lab,mutation):
    e,_,c=lab;payload=diagnostic_payload()
    q=payload['qualification_input']
    if mutation=='wrong_model':q['candidates'][0]['model']='Other camera'
    elif mutation=='wrong_profile':q['candidates'][0]['interface_profile']='UNKNOWN/1'
    elif mutation=='unverified_basis':q['basis']='UNVERIFIED_DECLARATION'
    elif mutation=='duplicate':payload['diagnostic_candidate_indices']=[0,0]
    elif mutation=='out_of_range':payload['diagnostic_candidate_indices']=[1]
    elif mutation=='bool':payload['diagnostic_candidate_indices']=[True]
    elif mutation=='no_qualification':del payload['qualification_input']
    else:payload['diagnostics']={'physical_units_tested':1}
    assert c.post(BASE,json=payload).status_code==422
    with e.connect() as db:assert db.execute(text('SELECT count(*) FROM forest_deployment_dossiers')).scalar_one()==0


def test_diagnostic_tampering_detected_even_after_outer_digest_recalculated(lab):
    import json,hashlib
    e,_,c=lab
    d=c.post(BASE,json=diagnostic_payload()).json()
    body=d['payload'];body['diagnostics']['physical_units_tested']=1
    raw=json.dumps(body,sort_keys=True,separators=(',',':'),ensure_ascii=True)
    with e.begin() as db:
        db.execute(text('UPDATE forest_deployment_dossiers SET payload=:p,digest=:d'),
            dict(p=raw,d=hashlib.sha256(raw.encode()).hexdigest()))
    assert c.get(BASE+'/'+d['id']+'/engineering-export').status_code==409


def test_all_server_owned_profile_fixtures():
    from app.dossier_diagnostics import fixture_arguments
    from app.oem_interoperability import PROFILES,evaluate_set
    result=evaluate_set([dict(profile=key,equipment_function=p.function,arguments=fixture_arguments(key))
        for key,p in PROFILES.items()])
    assert result['missing_profile_functions']==[]
    assert result['review_required'] is False
    assert result['physical_acceptance_verified'] is False


def lifecycle_payload():
    p=diagnostic_payload()
    p['lifecycle_input']={'planning_date':'2026-12-03','candidates':[{'candidate_index':0,'tasks':[
        {'kind':'COMMISSIONING','target_date':'2026-12-02','evidence_index':0,'responsibility':'IT'},
        {'kind':'INSPECTION','target_date':'2026-12-03'},
        {'kind':'PREVENTIVE_SERVICE','target_date':'2027-01-03'}]}]}
    return p

def test_lifecycle_dossier_replay_and_export(lab):
    _,_,c=lab
    p=lifecycle_payload();r=c.post(BASE,json=p);assert r.status_code==201,r.text
    d=r.json();body=d['payload'];plan=body['lifecycle']
    assert plan['qualification_sha256']==body['qualification']['declaration_sha256']
    assert plan['physical_assets_verified']==0 and plan['physical_activation_authorized'] is False
    assert plan['procurement_authorized_inr']==0 and plan['status']=='HOLD_UNVERIFIED'
    candidate=plan['candidate_plans'][0]
    assert candidate['physical_asset_count'] is None and candidate['warranty_validity_verified'] is False
    tasks={t['kind']:t for t in candidate['tasks']}
    assert tasks['COMMISSIONING']['planning_status']=='PAST_TARGET'
    assert tasks['INSPECTION']['days_from_planning_date']==0
    assert tasks['PREVENTIVE_SERVICE']['days_from_planning_date']==31
    assert tasks['CALIBRATION']['planning_status']=='UNSCHEDULED'
    assert all(t['completion_verified'] is False for t in tasks.values())
    assert c.post(BASE,json=p).status_code==200
    assert c.get(BASE+'/'+d['id']+'/engineering-export').json()['lifecycle']==plan
    p['lifecycle_input']['planning_date']='2026-12-04'
    assert c.post(BASE,json=p).status_code==409

@pytest.mark.parametrize('mutation',['index','evidence','date','duplicate_task','duplicate_candidate','bool_index','completion','no_qualification','invalid_kind'])
def test_lifecycle_rejects_invalid_declarations(lab,mutation):
    e,_,c=lab;p=lifecycle_payload()
    q=p['lifecycle_input'];row=q['candidates'][0];task=row['tasks'][0]
    if mutation=='index':row['candidate_index']=1
    elif mutation=='evidence':task['evidence_index']=1
    elif mutation=='date':task['target_date']='2026-02-30'
    elif mutation=='duplicate_task':row['tasks'].append(task.copy())
    elif mutation=='duplicate_candidate':q['candidates'].append(row.copy())
    elif mutation=='bool_index':row['candidate_index']=True
    elif mutation=='completion':task['completion_verified']=True
    elif mutation=='no_qualification':del p['qualification_input'];del p['diagnostic_candidate_indices']
    else:task['kind']='PHYSICAL_APPROVAL'
    assert c.post(BASE,json=p).status_code==422
    with e.connect() as db:assert db.execute(text('SELECT count(*) FROM forest_deployment_dossiers')).scalar_one()==0

def test_lifecycle_rehashed_tampering_rejected(lab):
    import json,hashlib
    e,_,c=lab;d=c.post(BASE,json=lifecycle_payload()).json()
    body=d['payload'];body['lifecycle']['maintenance_completion_verified']=True
    raw=json.dumps(body,sort_keys=True,separators=(',',':'),ensure_ascii=True)
    with e.begin() as db:db.execute(text('UPDATE forest_deployment_dossiers SET payload=:p,digest=:d'),dict(p=raw,d=hashlib.sha256(raw.encode()).hexdigest()))
    assert c.get(BASE+'/'+d['id']+'/engineering-export').status_code==409

def test_legacy_dossier_does_not_gain_lifecycle(lab):
    _,_,c=lab;d=c.post(BASE,json=diagnostic_payload()).json()
    assert 'lifecycle' not in d['payload']
    assert 'lifecycle' not in c.get(BASE+'/'+d['id']+'/engineering-export').json()


def commissioning_payload():
    p=lifecycle_payload()
    p['commissioning_input']={'basis':'SYNTHETIC_SCENARIO','assets':[{
        'candidate_index':0,'serial_number':'FIXTURE-SERIAL-001','asset_tag':'FIXTURE-TAG-001',
        'declared_firmware':'fixture-v1','declaration_date':'2026-12-03',
        'checks':[{'kind':'ASSET_IDENTITY','disposition':'DECLARED_PASS','evidence':{
            'kind':'ASSET_RECORD','reference':'fixture://asset-record','revision':'1',
            'source_date':'2026-12-03','document_sha256':'a'*64}},
            {'kind':'CALIBRATION','disposition':'DECLARED_NOT_APPLICABLE','reason':'Fixture only'}]}]}
    return p

def test_commissioning_declarations_bound_to_candidate_and_dossier(lab):
    from app.oem_interoperability import digest
    _,_,c=lab;p=commissioning_payload()
    r=c.post(BASE,json=p);assert r.status_code==201,r.text
    d=r.json();body=d['payload'];record=body['commissioning']
    assert record['qualification_sha256']==body['qualification']['declaration_sha256']
    assert record['engineering_input_sha256']==body['engineering']['input_sha256']
    assert record['status']=='HOLD_UNVERIFIED' and record['physical_assets_verified']==0
    assert record['physical_activation_authorized'] is False and record['procurement_authorized_inr']==0
    asset=record['assets'][0]
    assert asset['candidate_sha256']==digest(body['qualification']['declaration']['candidates'][0])
    assert asset['serial_number']=='FIXTURE-SERIAL-001'
    assert asset['physical_identity_verified'] is False and asset['installation_accepted'] is False
    assert asset['calibration_verified'] is False and asset['independent_acceptance_verified'] is False
    checks={x['kind']:x for x in asset['checks']}
    assert checks['ASSET_IDENTITY']['disposition']=='DECLARED_PASS'
    assert checks['INSTALLATION_INSPECTION']['disposition']=='UNKNOWN'
    assert checks['CALIBRATION']['disposition']=='DECLARED_NOT_APPLICABLE'
    assert all(x['document_bytes_verified'] is False and x['independent_verification_completed'] is False for x in checks.values())
    assert record['coverage']==[dict(candidate_index=0,declared_quantity=1,declared_instances=1,unallocated_instances=0)]
    assert record['commissioning_sha256']==digest({k:v for k,v in record.items() if k!='commissioning_sha256'})
    assert c.post(BASE,json=p).status_code==200
    assert c.get(BASE+'/'+d['id']+'/engineering-export').json()['commissioning']==record
    p['commissioning_input']['assets'][0]['serial_number']='FIXTURE-SERIAL-002'
    assert c.post(BASE,json=p).status_code==409

@pytest.mark.parametrize('mutation',['quantity','duplicate_serial','duplicate_tag','unknown_candidate','bool_index','invalid_date','future_evidence','wrong_evidence','missing_evidence','forged_acceptance','invalid_na','no_reason','duplicate_check','basis','no_qualification'])
def test_commissioning_invalid_declarations(lab,mutation):
    from copy import deepcopy
    e,_,c=lab;p=commissioning_payload()
    plan=p['commissioning_input'];asset=plan['assets'][0];check=asset['checks'][0]
    if mutation in ('quantity','duplicate_serial','duplicate_tag'):
        second=deepcopy(asset)
        second['serial_number']='FIXTURE-SERIAL-002'
        second['asset_tag']='FIXTURE-TAG-002'
        if mutation!='quantity':
            p['engineering_input']['equipment'][0]['quantity']=2
            p['qualification_input']['candidates'][0]['quantity']=2
            from app.hierarchy_bom import SiteDesign
            from app.design_snapshot import input_digest
            # Use the fixture's existing verified identity from the submitted design.
            original=c.post(BASE,json=commissioning_payload())
            assert original.status_code==201,original.text
            design=SiteDesign.model_validate(p['engineering_input'])
            actor=original.json()['payload']['submitter']
            p['engineering_input_sha256']=input_digest(design,'org','beat',actor)
            p['request_key']='duplicate-identity'
        if mutation=='duplicate_serial':second['serial_number']=asset['serial_number'].lower()
        if mutation=='duplicate_tag':second['asset_tag']=asset['asset_tag'].lower()
        plan['assets'].append(second)
    elif mutation=='unknown_candidate':asset['candidate_index']=1
    elif mutation=='bool_index':asset['candidate_index']=True
    elif mutation=='invalid_date':asset['declaration_date']='2026-02-30'
    elif mutation=='future_evidence':check['evidence']['source_date']='2026-12-04'
    elif mutation=='wrong_evidence':check['evidence']['kind']='CATALOGUE'
    elif mutation=='missing_evidence':del check['evidence']
    elif mutation=='forged_acceptance':asset['installation_accepted']=True
    elif mutation=='invalid_na':check.update(disposition='DECLARED_NOT_APPLICABLE',evidence=None,reason='Not applicable')
    elif mutation=='no_reason':del asset['checks'][1]['reason']
    elif mutation=='duplicate_check':asset['checks'].append(deepcopy(check))
    elif mutation=='basis':plan['basis']='UNVERIFIED_DECLARATION'
    else:
        del p['qualification_input'];del p['diagnostic_candidate_indices'];del p['lifecycle_input']
    assert c.post(BASE,json=p).status_code==422
    with e.connect() as db:assert db.execute(text('SELECT count(*) FROM forest_deployment_dossiers')).scalar_one()==(1 if mutation in ('duplicate_serial','duplicate_tag') else 0)

def test_commissioning_forged_record_rejected_after_rehash(lab):
    from app.design_snapshot import canonical
    import hashlib
    e,_,c=lab
    d=c.post(BASE,json=commissioning_payload()).json()
    body=d['payload'];record=body['commissioning']
    record['assets'][0]['installation_accepted']=True
    record['commissioning_sha256']=hashlib.sha256(canonical({k:v for k,v in record.items() if k!='commissioning_sha256'}).encode('ascii')).hexdigest()
    raw=canonical(body)
    with e.begin() as db:db.execute(text('UPDATE forest_deployment_dossiers SET payload=:p,digest=:d'),dict(p=raw,d=hashlib.sha256(raw.encode()).hexdigest()))
    assert c.get(BASE+'/'+d['id']+'/engineering-export').status_code==409

def test_legacy_lifecycle_dossier_unchanged(lab):
    _,_,c=lab;d=c.post(BASE,json=lifecycle_payload()).json()
    assert 'commissioning' not in d['payload']
    assert 'commissioning' not in c.get(BASE+'/'+d['id']+'/engineering-export').json()
