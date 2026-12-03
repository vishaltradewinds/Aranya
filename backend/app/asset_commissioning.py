"""Equipment-instance commissioning declarations, not a physical asset register.

References and identity fields are unverified. No site visit, certificate
validation, work authorization, installation acceptance or activation occurs.
"""
from datetime import date
from hashlib import sha256
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator
from .oem_qualification import QualificationIn,EvidenceRef

CONTRACT='ARANYA-ASU-COMMISSIONING-DECLARATION/1'
CHECKS=('ASSET_IDENTITY','INSTALLATION_INSPECTION','CALIBRATION','FUNCTIONAL_TEST','INDEPENDENT_ACCEPTANCE')
KINDS={
    'ASSET_IDENTITY':{'ASSET_RECORD'},
    'INSTALLATION_INSPECTION':{'SITE_SURVEY','TEST_REPORT'},
    'CALIBRATION':{'CALIBRATION'},
    'FUNCTIONAL_TEST':{'TEST_REPORT'},
    'INDEPENDENT_ACCEPTANCE':{'TEST_REPORT','CERTIFICATE'},
}
CheckKind=Literal['ASSET_IDENTITY','INSTALLATION_INSPECTION','CALIBRATION','FUNCTIONAL_TEST','INDEPENDENT_ACCEPTANCE']

class CheckDeclaration(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,frozen=True,str_strip_whitespace=True)
    kind:CheckKind
    disposition:Literal['DECLARED_PASS','DECLARED_FAIL','DECLARED_NOT_APPLICABLE']
    evidence:EvidenceRef|None=None
    reason:str|None=Field(default=None,min_length=1,max_length=300)

    @model_validator(mode='after')
    def evidence_kind(self):
        if self.disposition=='DECLARED_NOT_APPLICABLE':
            if self.kind in ('ASSET_IDENTITY','INSTALLATION_INSPECTION','FUNCTIONAL_TEST','INDEPENDENT_ACCEPTANCE') or not self.reason or self.evidence is not None:
                raise ValueError('Only calibration may have a reasoned unverified non-applicability declaration')
        elif self.evidence is None or self.evidence.kind not in KINDS[self.kind]:
            raise ValueError('Equipment-specific evidence reference required')
        return self

class AssetDeclaration(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,frozen=True,str_strip_whitespace=True)
    candidate_index:int=Field(ge=0,le=27)
    serial_number:str=Field(min_length=1,max_length=120,pattern=r'^[A-Za-z0-9][A-Za-z0-9._/-]*$')
    asset_tag:str=Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
    declared_firmware:str|None=Field(default=None,min_length=1,max_length=120)
    declaration_date:str=Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    checks:list[CheckDeclaration]=Field(default_factory=list,max_length=5)

    @model_validator(mode='after')
    def unique_checks(self):
        date.fromisoformat(self.declaration_date)
        if len({x.kind for x in self.checks})!=len(self.checks):
            raise ValueError('Duplicate commissioning check')
        if any(x.evidence and date.fromisoformat(x.evidence.source_date)>date.fromisoformat(self.declaration_date) for x in self.checks):
            raise ValueError('Evidence date after declaration date')
        return self

class CommissioningIn(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,frozen=True)
    basis:Literal['SYNTHETIC_SCENARIO','UNVERIFIED_DECLARATION']
    assets:list[AssetDeclaration]=Field(min_length=1,max_length=100)

def commissioning_snapshot(qualification:QualificationIn,record,plan:CommissioningIn,canonical):
    plan=CommissioningIn.model_validate_json(plan.model_dump_json())
    declaration=qualification.model_dump(mode='json')
    if canonical(record['declaration'])!=canonical(declaration) or plan.basis!=qualification.basis:
        raise ValueError('Qualification or evidence basis mismatch')
    counts={};serials=set();tags=set();rows=[]
    for asset in plan.assets:
        index=asset.candidate_index
        if index>=len(qualification.candidates):
            raise ValueError('Unknown candidate')
        candidate=qualification.candidates[index]
        identity=(candidate.manufacturer.casefold(),asset.serial_number.casefold())
        tag=asset.asset_tag.casefold()
        if identity in serials or tag in tags:
            raise ValueError('Duplicate declared equipment identity')
        serials.add(identity);tags.add(tag)
        counts[index]=counts.get(index,0)+1
        if counts[index]>candidate.quantity:
            raise ValueError('Declared instances exceed candidate quantity')
        checks={x.kind:x for x in asset.checks}
        projected=[]
        for kind in CHECKS:
            check=checks.get(kind)
            evidence=check.evidence.model_dump(mode='json') if check and check.evidence else None
            projected.append(dict(kind=kind,disposition=check.disposition if check else 'UNKNOWN',
                evidence_reference_sha256=sha256(canonical(evidence).encode('ascii')).hexdigest() if evidence else None,
                document_bytes_verified=False,independent_verification_completed=False))
        rows.append(dict(candidate_index=index,candidate_sha256=sha256(canonical(declaration['candidates'][index]).encode('ascii')).hexdigest(),
            function=candidate.function,manufacturer=candidate.manufacturer,model=candidate.model,
            serial_number=asset.serial_number,asset_tag=asset.asset_tag,declared_firmware=asset.declared_firmware,
            firmware_comparison='UNKNOWN' if asset.declared_firmware is None or candidate.firmware is None else
                'DECLARED_MATCH' if asset.declared_firmware==candidate.firmware else 'DECLARED_MISMATCH',
            checks=projected,physical_identity_verified=False,installation_accepted=False,
            calibration_verified=False,independent_acceptance_verified=False,status='HOLD_UNVERIFIED'))
    coverage=[dict(candidate_index=i,declared_quantity=c.quantity,declared_instances=counts.get(i,0),
        unallocated_instances=c.quantity-counts.get(i,0)) for i,c in enumerate(qualification.candidates)]
    result=dict(contract=CONTRACT,qualification_sha256=record['declaration_sha256'],
        engineering_input_sha256=record['engineering_input_sha256'],declaration=plan.model_dump(mode='json'),
        assets=rows,coverage=coverage,physical_assets_verified=0,document_bytes_verified=False,
        independent_acceptance_verified=False,statutory_authorization_verified=False,
        physical_activation_authorized=False,procurement_authorized_inr=0,status='HOLD_UNVERIFIED')
    return {**result,'commissioning_sha256':sha256(canonical(result).encode('ascii')).hexdigest()}
