"""Deterministic, read-only synthetic evidence assembly, not fire inference."""
from hashlib import sha256
import json
from cryptography.exceptions import InvalidSignature
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy import text
from .auth import Principal, current_forest_principal
from .forest_rbac import role_permits
from .asu_sets import _SCOPE
from .spatial_workspace import _UNIT, _GRID, valid_bounds, contains
from .wildfire_review import _AUTHORITY as REVIEW_AUTHORITY
from .measurement_monitor import project
from .device_provisioning import digest
from .virtual_signed_intake import SetSignedPayload
from .evidence_evaluation import evaluate
from .fsi_adapter import compare_fixture
from .fsi_register import FixtureIn, grant, decode_fixture, load_fixture, store_fixture

LIMIT = 100


def observation_evidence(c, p, row, frame):
    expected = frame.observation()
    if expected is None:
        if row['observation_id'] is not None:
            raise ValueError('Unexpected observation link')
        return None
    data = {k:expected[k] for k in ('kind','observed_at','note','simulated')}
    checksum = sha256(json.dumps(data,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
    obs = c.execute(text('''SELECT id,kind,observed_at,note,simulated,payload_sha256,submitted_by,client_event_id
        FROM wildfire_observations WHERE id=:id AND organization_id=:org AND unit_id=:unit'''),
        {**p,'id':row['observation_id']}).mappings().one_or_none()
    if (obs is None or obs['payload_sha256']!=checksum or not obs['simulated']
            or any(obs[k]!=data[k] for k in ('kind','observed_at','note'))
            or obs['submitted_by']!=p['operator']
            or obs['client_event_id']!=f"signed:{p['key']}:{p['run']}:{row['sequence']}"):
        raise ValueError('Observation evidence mismatch')
    review = c.execute(text('SELECT decision,source_digest,reviewed_by FROM wildfire_review_decisions WHERE observation_id=:id'),{'id':obs['id']}).mappings().one_or_none()
    if review is not None and (review['source_digest']!=checksum or review['reviewed_by']==obs['submitted_by'] or review['decision'] not in ('SIMULATED_FIRE_SUPPORTED','DISMISSED')):
        raise ValueError('Independent review mismatch')
    return {'observation_id':obs['id'],'kind':obs['kind'],'source_digest':checksum,
            'review_status':review['decision'] if review else 'PENDING_INDEPENDENT_REVIEW'}




def assessment_context(c,p,lock):
    if not c.execute(text(REVIEW_AUTHORITY+(lock+' OF r,g,f,o,u' if lock else '')),p).first():
        raise HTTPException(404,'Assessment context not found')
    bounds=c.execute(text(_UNIT+(lock+' OF e,p,g,f,o,u' if lock else '')),p).mappings().one_or_none()
    scope=_SCOPE.replace('WHERE s.organization_id','JOIN forest_synthetic_set_points z ON (z.organization_id,z.unit_id,z.set_id)=(s.organization_id,s.unit_id,s.id)\nWHERE s.organization_id',1)
    point=c.execute(text('SELECT z.x,z.y '+scope+' AND s.id=:set AND z.active=true'+(lock+' OF s,p,g,f,o,u,z' if lock else '')),p).mappings().one_or_none()
    if bounds is None or point is None: raise HTTPException(404,'Assessment context not found')
    if not valid_bounds(bounds) or not contains(bounds,point): raise HTTPException(409,'Spatial integrity failure')
    if lock:
        if not c.execute(text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname='postgis')")).scalar_one(): raise HTTPException(503,'PostGIS unavailable')
        if not c.execute(text('SELECT ST_Covers(ST_MakeEnvelope(:xmin,:ymin,:xmax,:ymax,0),ST_SetSRID(ST_MakePoint(:x,:y),0))'),{**bounds,**point}).scalar_one(): raise HTTPException(409,'Spatial containment failure')
    return bounds,point

def make_spatial_assessment_router(engine, *, simulation: bool):
    router=APIRouter(prefix='/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/spatial-assessment',tags=['synthetic-spatial-assessment'])

    @router.post('/satellite-fixtures',status_code=201)
    def ingest(body: FixtureIn, response: Response, unit_id: str=Path(min_length=1,max_length=40),
               set_id: str=Path(pattern=r'^[A-Za-z0-9_-]{1,36}
    def read(response: Response, unit_id: str=Path(min_length=1,max_length=40),
             set_id: str=Path(pattern=r'^[A-Za-z0-9_-]{1,36}$'), run: str=Query(pattern=r'^[a-z0-9-]{1,20}$'),
             fixture_sha256: str | None=Query(default=None,pattern=r'^[0-9a-f]{64}
        p=dict(org=principal.organization_id,unit=unit_id,set=set_id,run=run,actor=principal.user_id,role=principal.role.value)
        with engine.begin() as c:
            if c.dialect.name=='sqlite': c.exec_driver_sql('BEGIN'); lock=''
            elif c.dialect.name=='postgresql': lock=' FOR SHARE'
            else: raise HTTPException(503,'Unsupported database')
            bounds,point=assessment_context(c,p,lock)
            raw=None
            if fixture_sha256 is not None:
                grant(c,p,lock,'can_read')
                raw,batch,_=load_fixture(c,{**p,'sha':fixture_sha256},lock)
                if any(not contains(bounds,{'x':a.x,'y':a.y}) for a in batch.alerts):
                    raise HTTPException(409,'Satellite fixture outside current envelope')
            rows=c.execute(text('''SELECT k.id AS key,k.actor_id AS operator,k.device,k.public_key_hex AS pub,k.active,
                e.sequence,e.payload_hex,e.signature_hex,e.payload_sha256,e.observation_id,e.received_at
                FROM virtual_device_keys k JOIN virtual_signed_events e ON e.key_id=k.id
                WHERE k.organization_id=:org AND k.unit_id=:unit AND k.set_id=:set AND e.run=:run
                ORDER BY k.id,e.sequence LIMIT 101'''+(lock+' OF k,e' if lock else '')),p).mappings().all()
            if len(rows)>LIMIT: raise HTTPException(409,'Assessment evidence limit exceeded; no partial inference')
            evidence=[]
            try:
                for row in rows:
                    binding={**p,**row}
                    r=c.execute(text('''SELECT digest,approved_by,approved_at,registered_by,revoked_by,revoked_at
                        FROM virtual_device_provision_records WHERE key_id=:key'''+lock),binding).mappings().one_or_none()
                    if r is None or not r['approved_by'] or not r['approved_at'] or r['approved_by']==r['registered_by'] or r['digest']!=digest(binding):
                        raise ValueError('Invalid provisioning provenance')
                    numeric=project(row,row,binding)
                    frame=SetSignedPayload.model_validate_json(bytes.fromhex(row['payload_hex'])).frame
                    obs=observation_evidence(c,binding,row,frame)
                    evidence.append({'key_id':row['key'],'device':row['device'],'sequence':row['sequence'],'payload_sha256':row['payload_sha256'],
                        'observed_at':frame.observed_at.isoformat(),'credential_active':bool(row['active']) and not r['revoked_by'] and not r['revoked_at'],
                        'measurements':numeric['measurements'] if numeric else [],'observation':obs})
            except (ValueError,TypeError,InvalidSignature,OverflowError):
                raise HTTPException(409,'Assessment evidence integrity failure') from None
        try:
            advisory=evaluate(evidence)
        except (ValueError,TypeError,KeyError):
            raise HTTPException(409,'Advisory consistency failure') from None
        signals=[x['observation'] for x in evidence if x['observation'] is not None]
        measurements=[m for x in evidence for m in x['measurements']]
        pending=sum(x['review_status']=='PENDING_INDEPENDENT_REVIEW' for x in signals)
        state='REVIEW_REQUIRED' if pending else 'SYNTHETIC_SIGNALS_REVIEWED' if signals else 'MEASUREMENTS_ONLY' if measurements else 'NO_CANDIDATE_EVIDENCE'
        result={'set_id':set_id,'run':run,'grid':_GRID,'current_set_position':dict(point),'position_at_event_verified':False,
                'evidence':evidence,'receipt_count':len(evidence),'measurement_count':len(measurements),'suspect_or_invalid_count':sum(m['quality']!='SIMULATED_OK' for m in measurements),
                'pending_independent_reviews':pending,'assessment_state':state,'algorithm':'DETERMINISTIC_EVIDENCE_ASSEMBLY/1',
                'advisory':advisory,'confidence':None,'simulated':True,'operational_incident':False,'physical_activation_authorized':False}
        if raw is not None:
            try:
                result['satellite_comparison']=compare_fixture(raw,result,radius=radius,window_seconds=window_seconds)
            except (ValueError,TypeError,KeyError,OverflowError):
                raise HTTPException(409,'Satellite comparison integrity failure') from None
        return result
    return router
), principal: Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation or not all(role_permits(principal.role,a) for a in ('spatial:read','measurement:read','wildfire:review')):
            raise HTTPException(403,'Synthetic satellite import not permitted')
        p=dict(org=principal.organization_id,unit=unit_id,set=set_id,actor=principal.user_id,role=principal.role.value)
        with engine.begin() as c:
            if c.dialect.name=='sqlite': c.exec_driver_sql('BEGIN IMMEDIATE'); lock=''
            elif c.dialect.name=='postgresql': lock=' FOR SHARE'
            else: raise HTTPException(503,'Unsupported database')
            bounds,_=assessment_context(c,p,lock)
            grant(c,p,lock,'can_import')
            raw,batch=decode_fixture(body,bounds)
            inserted,receipt=store_fixture(c,p,lock,raw,batch)
            if not inserted: response.status_code=200
        return receipt

    @router.get('')
    def read(response: Response, unit_id: str=Path(min_length=1,max_length=40),
             set_id: str=Path(pattern=r'^[A-Za-z0-9_-]{1,36}$'), run: str=Query(pattern=r'^[a-z0-9-]{1,20}$'),
             principal: Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation or not all(role_permits(principal.role,a) for a in ('spatial:read','measurement:read','wildfire:review')):
            raise HTTPException(403,'Synthetic assessment not permitted')
        p=dict(org=principal.organization_id,unit=unit_id,set=set_id,run=run,actor=principal.user_id,role=principal.role.value)
        with engine.begin() as c:
            if c.dialect.name=='sqlite': c.exec_driver_sql('BEGIN'); lock=''
            elif c.dialect.name=='postgresql': lock=' FOR SHARE'
            else: raise HTTPException(503,'Unsupported database')
            bounds,point=assessment_context(c,p,lock)
            raw=None
            if fixture_sha256 is not None:
                grant(c,p,lock,'can_read')
                raw,batch,_=load_fixture(c,{**p,'sha':fixture_sha256},lock)
                if any(not contains(bounds,{'x':a.x,'y':a.y}) for a in batch.alerts):
                    raise HTTPException(409,'Satellite fixture outside current envelope')
            rows=c.execute(text('''SELECT k.id AS key,k.actor_id AS operator,k.device,k.public_key_hex AS pub,k.active,
                e.sequence,e.payload_hex,e.signature_hex,e.payload_sha256,e.observation_id,e.received_at
                FROM virtual_device_keys k JOIN virtual_signed_events e ON e.key_id=k.id
                WHERE k.organization_id=:org AND k.unit_id=:unit AND k.set_id=:set AND e.run=:run
                ORDER BY k.id,e.sequence LIMIT 101'''+(lock+' OF k,e' if lock else '')),p).mappings().all()
            if len(rows)>LIMIT: raise HTTPException(409,'Assessment evidence limit exceeded; no partial inference')
            evidence=[]
            try:
                for row in rows:
                    binding={**p,**row}
                    r=c.execute(text('''SELECT digest,approved_by,approved_at,registered_by,revoked_by,revoked_at
                        FROM virtual_device_provision_records WHERE key_id=:key'''+lock),binding).mappings().one_or_none()
                    if r is None or not r['approved_by'] or not r['approved_at'] or r['approved_by']==r['registered_by'] or r['digest']!=digest(binding):
                        raise ValueError('Invalid provisioning provenance')
                    numeric=project(row,row,binding)
                    frame=SetSignedPayload.model_validate_json(bytes.fromhex(row['payload_hex'])).frame
                    obs=observation_evidence(c,binding,row,frame)
                    evidence.append({'key_id':row['key'],'device':row['device'],'sequence':row['sequence'],'payload_sha256':row['payload_sha256'],
                        'observed_at':frame.observed_at.isoformat(),'credential_active':bool(row['active']) and not r['revoked_by'] and not r['revoked_at'],
                        'measurements':numeric['measurements'] if numeric else [],'observation':obs})
            except (ValueError,TypeError,InvalidSignature,OverflowError):
                raise HTTPException(409,'Assessment evidence integrity failure') from None
        try:
            advisory=evaluate(evidence)
        except (ValueError,TypeError,KeyError):
            raise HTTPException(409,'Advisory consistency failure') from None
        signals=[x['observation'] for x in evidence if x['observation'] is not None]
        measurements=[m for x in evidence for m in x['measurements']]
        pending=sum(x['review_status']=='PENDING_INDEPENDENT_REVIEW' for x in signals)
        state='REVIEW_REQUIRED' if pending else 'SYNTHETIC_SIGNALS_REVIEWED' if signals else 'MEASUREMENTS_ONLY' if measurements else 'NO_CANDIDATE_EVIDENCE'
        return {'set_id':set_id,'run':run,'grid':_GRID,'current_set_position':dict(point),'position_at_event_verified':False,
                'evidence':evidence,'receipt_count':len(evidence),'measurement_count':len(measurements),'suspect_or_invalid_count':sum(m['quality']!='SIMULATED_OK' for m in measurements),
                'pending_independent_reviews':pending,'assessment_state':state,'algorithm':'DETERMINISTIC_EVIDENCE_ASSEMBLY/1',
                'advisory':advisory,'confidence':None,'simulated':True,'operational_incident':False,'physical_activation_authorized':False}
    return router
),
             radius: int=Query(default=0,ge=0,le=1000000), window_seconds: int=Query(default=60,ge=0,le=86400),
             principal: Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation or not all(role_permits(principal.role,a) for a in ('spatial:read','measurement:read','wildfire:review')):
            raise HTTPException(403,'Synthetic assessment not permitted')
        p=dict(org=principal.organization_id,unit=unit_id,set=set_id,run=run,actor=principal.user_id,role=principal.role.value)
        with engine.begin() as c:
            if c.dialect.name=='sqlite': c.exec_driver_sql('BEGIN'); lock=''
            elif c.dialect.name=='postgresql': lock=' FOR SHARE'
            else: raise HTTPException(503,'Unsupported database')
            bounds,point=assessment_context(c,p,lock)
            raw=None
            if fixture_sha256 is not None:
                grant(c,p,lock,'can_read')
                raw,batch,_=load_fixture(c,{**p,'sha':fixture_sha256},lock)
                if any(not contains(bounds,{'x':a.x,'y':a.y}) for a in batch.alerts):
                    raise HTTPException(409,'Satellite fixture outside current envelope')
            rows=c.execute(text('''SELECT k.id AS key,k.actor_id AS operator,k.device,k.public_key_hex AS pub,k.active,
                e.sequence,e.payload_hex,e.signature_hex,e.payload_sha256,e.observation_id,e.received_at
                FROM virtual_device_keys k JOIN virtual_signed_events e ON e.key_id=k.id
                WHERE k.organization_id=:org AND k.unit_id=:unit AND k.set_id=:set AND e.run=:run
                ORDER BY k.id,e.sequence LIMIT 101'''+(lock+' OF k,e' if lock else '')),p).mappings().all()
            if len(rows)>LIMIT: raise HTTPException(409,'Assessment evidence limit exceeded; no partial inference')
            evidence=[]
            try:
                for row in rows:
                    binding={**p,**row}
                    r=c.execute(text('''SELECT digest,approved_by,approved_at,registered_by,revoked_by,revoked_at
                        FROM virtual_device_provision_records WHERE key_id=:key'''+lock),binding).mappings().one_or_none()
                    if r is None or not r['approved_by'] or not r['approved_at'] or r['approved_by']==r['registered_by'] or r['digest']!=digest(binding):
                        raise ValueError('Invalid provisioning provenance')
                    numeric=project(row,row,binding)
                    frame=SetSignedPayload.model_validate_json(bytes.fromhex(row['payload_hex'])).frame
                    obs=observation_evidence(c,binding,row,frame)
                    evidence.append({'key_id':row['key'],'device':row['device'],'sequence':row['sequence'],'payload_sha256':row['payload_sha256'],
                        'observed_at':frame.observed_at.isoformat(),'credential_active':bool(row['active']) and not r['revoked_by'] and not r['revoked_at'],
                        'measurements':numeric['measurements'] if numeric else [],'observation':obs})
            except (ValueError,TypeError,InvalidSignature,OverflowError):
                raise HTTPException(409,'Assessment evidence integrity failure') from None
        try:
            advisory=evaluate(evidence)
        except (ValueError,TypeError,KeyError):
            raise HTTPException(409,'Advisory consistency failure') from None
        signals=[x['observation'] for x in evidence if x['observation'] is not None]
        measurements=[m for x in evidence for m in x['measurements']]
        pending=sum(x['review_status']=='PENDING_INDEPENDENT_REVIEW' for x in signals)
        state='REVIEW_REQUIRED' if pending else 'SYNTHETIC_SIGNALS_REVIEWED' if signals else 'MEASUREMENTS_ONLY' if measurements else 'NO_CANDIDATE_EVIDENCE'
        return {'set_id':set_id,'run':run,'grid':_GRID,'current_set_position':dict(point),'position_at_event_verified':False,
                'evidence':evidence,'receipt_count':len(evidence),'measurement_count':len(measurements),'suspect_or_invalid_count':sum(m['quality']!='SIMULATED_OK' for m in measurements),
                'pending_independent_reviews':pending,'assessment_state':state,'algorithm':'DETERMINISTIC_EVIDENCE_ASSEMBLY/1',
                'advisory':advisory,'confidence':None,'simulated':True,'operational_incident':False,'physical_activation_authorized':False}
    return router
), principal: Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation or not all(role_permits(principal.role,a) for a in ('spatial:read','measurement:read','wildfire:review')):
            raise HTTPException(403,'Synthetic satellite import not permitted')
        p=dict(org=principal.organization_id,unit=unit_id,set=set_id,actor=principal.user_id,role=principal.role.value)
        with engine.begin() as c:
            if c.dialect.name=='sqlite': c.exec_driver_sql('BEGIN IMMEDIATE'); lock=''
            elif c.dialect.name=='postgresql': lock=' FOR SHARE'
            else: raise HTTPException(503,'Unsupported database')
            bounds,_=assessment_context(c,p,lock)
            grant(c,p,lock,'can_import')
            raw,batch=decode_fixture(body,bounds)
            inserted,receipt=store_fixture(c,p,lock,raw,batch)
            if not inserted: response.status_code=200
        return receipt

    @router.get('')
    def read(response: Response, unit_id: str=Path(min_length=1,max_length=40),
             set_id: str=Path(pattern=r'^[A-Za-z0-9_-]{1,36}$'), run: str=Query(pattern=r'^[a-z0-9-]{1,20}$'),
             principal: Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation or not all(role_permits(principal.role,a) for a in ('spatial:read','measurement:read','wildfire:review')):
            raise HTTPException(403,'Synthetic assessment not permitted')
        p=dict(org=principal.organization_id,unit=unit_id,set=set_id,run=run,actor=principal.user_id,role=principal.role.value)
        with engine.begin() as c:
            if c.dialect.name=='sqlite': c.exec_driver_sql('BEGIN'); lock=''
            elif c.dialect.name=='postgresql': lock=' FOR SHARE'
            else: raise HTTPException(503,'Unsupported database')
            bounds,point=assessment_context(c,p,lock)
            raw=None
            if fixture_sha256 is not None:
                grant(c,p,lock,'can_read')
                raw,batch,_=load_fixture(c,{**p,'sha':fixture_sha256},lock)
                if any(not contains(bounds,{'x':a.x,'y':a.y}) for a in batch.alerts):
                    raise HTTPException(409,'Satellite fixture outside current envelope')
            rows=c.execute(text('''SELECT k.id AS key,k.actor_id AS operator,k.device,k.public_key_hex AS pub,k.active,
                e.sequence,e.payload_hex,e.signature_hex,e.payload_sha256,e.observation_id,e.received_at
                FROM virtual_device_keys k JOIN virtual_signed_events e ON e.key_id=k.id
                WHERE k.organization_id=:org AND k.unit_id=:unit AND k.set_id=:set AND e.run=:run
                ORDER BY k.id,e.sequence LIMIT 101'''+(lock+' OF k,e' if lock else '')),p).mappings().all()
            if len(rows)>LIMIT: raise HTTPException(409,'Assessment evidence limit exceeded; no partial inference')
            evidence=[]
            try:
                for row in rows:
                    binding={**p,**row}
                    r=c.execute(text('''SELECT digest,approved_by,approved_at,registered_by,revoked_by,revoked_at
                        FROM virtual_device_provision_records WHERE key_id=:key'''+lock),binding).mappings().one_or_none()
                    if r is None or not r['approved_by'] or not r['approved_at'] or r['approved_by']==r['registered_by'] or r['digest']!=digest(binding):
                        raise ValueError('Invalid provisioning provenance')
                    numeric=project(row,row,binding)
                    frame=SetSignedPayload.model_validate_json(bytes.fromhex(row['payload_hex'])).frame
                    obs=observation_evidence(c,binding,row,frame)
                    evidence.append({'key_id':row['key'],'device':row['device'],'sequence':row['sequence'],'payload_sha256':row['payload_sha256'],
                        'observed_at':frame.observed_at.isoformat(),'credential_active':bool(row['active']) and not r['revoked_by'] and not r['revoked_at'],
                        'measurements':numeric['measurements'] if numeric else [],'observation':obs})
            except (ValueError,TypeError,InvalidSignature,OverflowError):
                raise HTTPException(409,'Assessment evidence integrity failure') from None
        try:
            advisory=evaluate(evidence)
        except (ValueError,TypeError,KeyError):
            raise HTTPException(409,'Advisory consistency failure') from None
        signals=[x['observation'] for x in evidence if x['observation'] is not None]
        measurements=[m for x in evidence for m in x['measurements']]
        pending=sum(x['review_status']=='PENDING_INDEPENDENT_REVIEW' for x in signals)
        state='REVIEW_REQUIRED' if pending else 'SYNTHETIC_SIGNALS_REVIEWED' if signals else 'MEASUREMENTS_ONLY' if measurements else 'NO_CANDIDATE_EVIDENCE'
        return {'set_id':set_id,'run':run,'grid':_GRID,'current_set_position':dict(point),'position_at_event_verified':False,
                'evidence':evidence,'receipt_count':len(evidence),'measurement_count':len(measurements),'suspect_or_invalid_count':sum(m['quality']!='SIMULATED_OK' for m in measurements),
                'pending_independent_reviews':pending,'assessment_state':state,'algorithm':'DETERMINISTIC_EVIDENCE_ASSEMBLY/1',
                'advisory':advisory,'confidence':None,'simulated':True,'operational_incident':False,'physical_activation_authorized':False}
    return router
