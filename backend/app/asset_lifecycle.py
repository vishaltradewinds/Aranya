"""Candidate-cohort lifecycle planning, not a commissioned asset register.

Dates and evidence references are declarations. Never infer service intervals,
installation, warranty validity or actual task completion from a catalogue.
"""
from datetime import date
from hashlib import sha256
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator
from .oem_qualification import QualificationIn

CONTRACT='ARANYA-ASU-LIFECYCLE-PLAN/1'
TASKS=('COMMISSIONING','CALIBRATION','INSPECTION','PREVENTIVE_SERVICE',
       'WARRANTY_REVIEW','REPLACEMENT_REVIEW')
Task=Literal['COMMISSIONING','CALIBRATION','INSPECTION','PREVENTIVE_SERVICE',
             'WARRANTY_REVIEW','REPLACEMENT_REVIEW']

class TaskIn(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,frozen=True,str_strip_whitespace=True)
    kind:Task
    target_date:str|None=Field(default=None,pattern=r'^\d{4}-\d{2}-\d{2}$')
    evidence_index:int|None=Field(default=None,ge=0,le=11)
    responsibility:str|None=Field(default=None,min_length=1,max_length=80)

    @model_validator(mode='after')
    def validate_date(self):
        if self.target_date is not None:date.fromisoformat(self.target_date)
        return self

class CandidatePlan(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,frozen=True)
    candidate_index:int=Field(ge=0,le=27)
    tasks:list[TaskIn]=Field(min_length=1,max_length=6)
    @model_validator(mode='after')
    def unique(self):
        if len({t.kind for t in self.tasks})!=len(self.tasks):
            raise ValueError('Duplicate lifecycle task')
        return self

class LifecycleIn(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,frozen=True)
    planning_date:str=Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    candidates:list[CandidatePlan]=Field(min_length=1,max_length=28)

    @model_validator(mode='after')
    def unique(self):
        date.fromisoformat(self.planning_date)
        if len({x.candidate_index for x in self.candidates})!=len(self.candidates):
            raise ValueError('Duplicate candidate plan')
        return self

def lifecycle_snapshot(qualification:QualificationIn,record,plan:LifecycleIn,canonical):
    """Reconcile exact qualified candidate declaration; deterministic at stated date."""
    plan=LifecycleIn.model_validate_json(plan.model_dump_json())
    declaration=qualification.model_dump(mode='json')
    if canonical(record['declaration'])!=canonical(declaration):
        raise ValueError('Qualification mismatch')
    planning_date=date.fromisoformat(plan.planning_date)
    by_index={x.candidate_index:x for x in plan.candidates}
    if any(i>=len(qualification.candidates) for i in by_index):
        raise ValueError('Unknown candidate index')
    rows=[]
    for index,candidate in enumerate(qualification.candidates):
        selected=by_index.get(index)
        taskmap={t.kind:t for t in selected.tasks} if selected else {}
        tasks=[]
        for kind in TASKS:
            task=taskmap.get(kind)
            target=task.target_date if task else None
            evidence_index=task.evidence_index if task else None
            if evidence_index is not None and evidence_index>=len(candidate.evidence):
                raise ValueError('Unknown candidate evidence reference')
            evidence=candidate.evidence[evidence_index].model_dump(mode='json') if evidence_index is not None else None
            delta=(date.fromisoformat(target)-planning_date).days if target else None
            tasks.append(dict(kind=kind,target_date=target,days_from_planning_date=delta,
                planning_status='UNSCHEDULED' if delta is None else 'PAST_TARGET' if delta<0 else 'TARGET_DATE' if delta==0 else 'FUTURE_TARGET',
                responsibility=task.responsibility if task else None,evidence_index=evidence_index,
                evidence_sha256=sha256(canonical(evidence).encode('ascii')).hexdigest() if evidence else None,
                completion_verified=False))
        rows.append(dict(candidate_index=index,function=candidate.function,declared_quantity=candidate.quantity,
            candidate_sha256=sha256(canonical(declaration['candidates'][index]).encode('ascii')).hexdigest(),
            declared_acquisition=candidate.acquisition,tasks=tasks,physical_asset_count=None,
            installed_asset_identity_verified=False,warranty_validity_verified=False))
    result=dict(contract=CONTRACT,qualification_sha256=record['declaration_sha256'],
        engineering_input_sha256=record['engineering_input_sha256'],declaration=plan.model_dump(mode='json'),
        candidate_plans=rows,physical_assets_verified=0,maintenance_completion_verified=False,
        document_bytes_verified=False,statutory_authorization_verified=False,physical_activation_authorized=False,
        procurement_authorized_inr=0,status='HOLD_UNVERIFIED')
    return {**result,'lifecycle_sha256':sha256(canonical(result).encode('ascii')).hexdigest()}
