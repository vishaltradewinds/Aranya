"""Project-local OEM evidence declarations; never equipment approval."""
from hashlib import sha256
from typing import Literal
from datetime import date
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .hierarchy_bom import SiteDesign,EQUIPMENT_FUNCTIONS

CONTRACT='ARANYA-ASU-OEM-EVIDENCE/1'

class EvidenceRef(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,frozen=True,str_strip_whitespace=True)
    kind: Literal['CATALOGUE','MANUAL','INTERFACE_PROFILE','CERTIFICATE','CALIBRATION','GOLDEN_SAMPLE','TEST_REPORT','QUOTE','VENDOR_AUTHORIZATION','ASSET_RECORD','SITE_SURVEY']
    reference: str=Field(min_length=1,max_length=300)
    revision: str=Field(min_length=1,max_length=80)
    source_date: str=Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    document_sha256: str | None=Field(default=None,pattern=r'^[0-9a-f]{64}$')

    @model_validator(mode='after')
    def valid_date(self):
        date.fromisoformat(self.source_date)
        return self


class EquipmentCandidate(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,frozen=True,str_strip_whitespace=True,allow_inf_nan=False)
    function: str=Field(pattern=r'^EQ(?:0[1-9]|1[0-4])$')
    manufacturer: str=Field(min_length=1,max_length=120)
    model: str=Field(min_length=1,max_length=120)
    sku: str | None=Field(default=None,min_length=1,max_length=120)
    firmware: str | None=Field(default=None,min_length=1,max_length=120)
    origin_declaration: str | None=Field(default=None,min_length=1,max_length=120)
    quantity: int=Field(ge=1,le=10000)
    acquisition: Literal['EXISTING_ASSET','NEW_CANDIDATE']
    interface_profile: str | None=Field(default=None,min_length=1,max_length=120)
    certification_applicability: Literal['UNKNOWN','DECLARED_APPLICABLE','DECLARED_NOT_APPLICABLE']='UNKNOWN'
    applicability_reason: str | None=Field(default=None,min_length=1,max_length=300)
    evidence: list[EvidenceRef]=Field(default_factory=list,max_length=12)

    @model_validator(mode='after')
    def declared_evidence(self):
        if self.certification_applicability!='UNKNOWN' and not self.applicability_reason:
            raise ValueError('Declared applicability requires a reason')
        identities=[(x.kind,x.reference,x.revision) for x in self.evidence]
        if len(identities)!=len(set(identities)):
            raise ValueError('Duplicate evidence reference')
        return self


class QualificationIn(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,frozen=True)
    basis: Literal['SYNTHETIC_SCENARIO','UNVERIFIED_DECLARATION']
    candidates: list[EquipmentCandidate]=Field(min_length=1,max_length=28)

    @model_validator(mode='after')
    def unique_candidates(self):
        identities=[(x.function,x.manufacturer.casefold(),x.model.casefold(),(x.sku or '').casefold(),x.acquisition)
            for x in self.candidates]
        if len(identities)!=len(set(identities)):
            raise ValueError('Duplicate candidate identity')
        return self


def qualification_snapshot(design:SiteDesign, qualification:QualificationIn, engineering_digest:str, canonical):
    """Bound declarations to design quantities and immutable input digest.

    Supplied hashes are declarations, not verification of actual documents.
    No URL is fetched and no certification status is inferred.
    """
    rows={x.function:x for x in design.equipment}
    totals={}
    for candidate in qualification.candidates:
        row=rows.get(candidate.function)
        if row is None or row.quantity==0:
            raise ValueError('Candidate requires explicit positive design quantity')
        key=(candidate.function,candidate.acquisition)
        totals[key]=totals.get(key,0)+candidate.quantity
        permitted=row.existing_quantity if candidate.acquisition=='EXISTING_ASSET' else row.quantity-row.existing_quantity
        if totals[key]>permitted:
            raise ValueError('Candidate quantity exceeds design acquisition quantity')
    coverage=[]
    for function in EQUIPMENT_FUNCTIONS:
        row=rows.get(function)
        existing=totals.get((function,'EXISTING_ASSET'),0)
        new=totals.get((function,'NEW_CANDIDATE'),0)
        coverage.append({'function':function,'required':None if row is None else row.quantity,
            'declared_existing':existing,'declared_new':new,
            'unallocated':None if row is None else row.quantity-existing-new})
    declaration=qualification.model_dump(mode='json')
    material={'contract':CONTRACT,'engineering_input_sha256':engineering_digest,'declaration':declaration}
    return {**material,'declaration_sha256':sha256(canonical(material).encode('ascii')).hexdigest(),
        'coverage':coverage,'document_bytes_verified':False,'certifications_verified':False,
        'commercial_terms_verified':False,'physical_acceptance_verified':False,
        'qualification_status':'HOLD_UNVERIFIED','procurement_authorized_inr':0,
        'physical_activation_authorized':False}
