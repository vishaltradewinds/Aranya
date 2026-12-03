"""Versioned engineering snapshot stored in the existing immutable dossier."""
import hashlib
import json
from fastapi import HTTPException
from .hierarchy_bom import SiteDesign,site_design
from .oem_qualification import QualificationIn,qualification_snapshot
from .dossier_diagnostics import diagnostic_snapshot
from .asset_lifecycle import LifecycleIn,lifecycle_snapshot
from .asset_commissioning import CommissioningIn,commissioning_snapshot

CONTRACT='ARANYA-ASU-DESIGN/1'


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)


def input_digest(payload,org,unit,actor):
    return hashlib.sha256(canonical({'organization_id':org,'unit_id':unit,'actor_id':actor,
        'input':payload.model_dump(mode='json')}).encode('ascii')).hexdigest()


def snapshot(payload,expected,org,unit,actor):
    digest=input_digest(payload,org,unit,actor)
    if digest!=expected:
        raise HTTPException(409,'Engineering input digest mismatch')
    return {'contract':CONTRACT,'input_sha256':digest,'input':payload.model_dump(mode='json'),
            'result':site_design(payload),'equipment_qualification':'HOLD_UNVERIFIED'}


def export_snapshot(row,org,unit):
    """Verify immutable envelope and design; no live recalculation substituted."""
    try:
        if hashlib.sha256(row['payload'].encode()).hexdigest()!=row['digest']:
            raise ValueError('Dossier integrity')
        body=json.loads(row['payload'])
        if not isinstance(body,dict) or 'engineering' not in body:
            raise HTTPException(404,'Engineering design not recorded')
        if (body['organization'],body['unit'],body['submitter'])!=(org,unit,row['submitted_by']):
            raise ValueError('Scope mismatch')
        design=body['engineering']
        if design['contract']!=CONTRACT:
            raise ValueError('Unsupported snapshot version')
        inputs=SiteDesign.model_validate_json(canonical(design['input']))
        if inputs.site_reference!=body['virtual_site']:
            raise ValueError('Site mismatch')
        expected=snapshot(inputs,design['input_sha256'],org,unit,row['submitted_by'])
        if canonical(expected)!=canonical(design):
            raise ValueError('Calculation mismatch')
        qualification=None
        diagnostics=None
        lifecycle=None
        commissioning=None
        if 'qualification' in body:
            qualification=body['qualification']
            declared=QualificationIn.model_validate_json(canonical(qualification['declaration']))
            rebuilt=qualification_snapshot(inputs,declared,design['input_sha256'],canonical)
            if canonical(rebuilt)!=canonical(qualification):
                raise ValueError('Qualification declaration mismatch')
        if 'diagnostics' in body:
            if qualification is None:
                raise ValueError('Missing qualification declaration')
            diagnostics=body['diagnostics']
            expected_diagnostics=diagnostic_snapshot(inputs,declared,qualification,diagnostics['selected_candidate_indices'])
            if canonical(expected_diagnostics)!=canonical(diagnostics):
                raise ValueError('Diagnostic evidence mismatch')
        if 'lifecycle' in body:
            if qualification is None:
                raise ValueError('Missing lifecycle qualification')
            lifecycle=body['lifecycle']
            plan=LifecycleIn.model_validate_json(canonical(lifecycle['declaration']))
            rebuilt=lifecycle_snapshot(declared,qualification,plan,canonical)
            if canonical(rebuilt)!=canonical(lifecycle):
                raise ValueError('Lifecycle plan mismatch')
        if 'commissioning' in body:
            if qualification is None:
                raise ValueError('Missing commissioning qualification')
            commissioning=body['commissioning']
            declaration=CommissioningIn.model_validate_json(canonical(commissioning['declaration']))
            rebuilt=commissioning_snapshot(declared,qualification,declaration,canonical)
            if canonical(rebuilt)!=canonical(commissioning):
                raise ValueError('Commissioning declaration mismatch')
    except HTTPException:
        raise
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
        raise HTTPException(409,'Engineering snapshot integrity failure') from None
    return {'contract':CONTRACT,'dossier_id':row['id'],'dossier_sha256':row['digest'],
            'unit_id':unit,'engineering':design,**({'qualification':qualification} if qualification is not None else {}),**({'diagnostics':diagnostics} if diagnostics is not None else {}),**({'lifecycle':lifecycle} if lifecycle is not None else {}),**({'commissioning':commissioning} if commissioning is not None else {}),'simulated':True,
            'procurement_authorized_inr':0,'physical_activation_authorized':False}
