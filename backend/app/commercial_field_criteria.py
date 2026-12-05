"""Synthetic mass-reconciliation criteria for nature-based economy handovers.

Not a legal-metrology standard, calibration method, forest permit, physical
verification, or payable-value determination. No default tolerances or claimed
regulatory thresholds. The relying party supplies the exact synthetic criterion
and its pinned digest outside the evidence packet.
"""
import base64
import json
import re
from decimal import Decimal, localcontext
from .commercial_verify_worker import verify,digest,keys,check,unique_pairs

CONTRACT="ARANYA-SYNTHETIC-MASS-RECONCILIATION/1"
MEASUREMENT="ARANYA-SYNTHETIC-MASS-MEASUREMENT/1"
MAX_MEASUREMENT_BYTES=4096

def identifier(v):
    return type(v) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,100}",v) is not None

def epoch(v):
    return type(v) is int and 0<=v<=253402300799

def mass(v):
    # Bounded exact decimal quantities in kg; no floating point arithmetic,
    # scientific notation, sign, leading zero or more than three decimals.
    check(type(v) is str and re.fullmatch(r"(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,3})?",v) is not None)
    return Decimal(v)

def result(report,criterion,state,reasons,**details):
    return {"contract":CONTRACT,"state":state,"reason_codes":reasons,
        "subject_id":report["subject_id"],"binding_digest":report["binding_digest"],
        "snapshot_digest":report["snapshot_digest"],"criteria_digest":digest(criterion),
        "synthetic":True,"source_provenance_verified":False,"observer_authority_verified":False,
        "instrument_calibration_verified":False,"physical_outcome_verified":False,
        "statutory_authorized":False,"payable":False,"production_authorized":False,**details}

def evaluate_mass(packet,criterion,*,expected_criteria_digest):
    report=verify(packet)
    keys(criterion,"contract synthetic criterion_id version reference subject_id task_id organization_id binding_digest snapshot_digest measurement_id observer_id observer_org_id instrument_id calibration_ref window_start window_end minimum_kg maximum_kg max_uncertainty_kg")
    check(criterion["contract"]==CONTRACT and criterion["synthetic"] is True
          and type(criterion["version"]) is int and criterion["version"]==1)
    check(all(identifier(criterion[k]) for k in ("criterion_id","subject_id","task_id",
        "organization_id","measurement_id","observer_id","observer_org_id","instrument_id","calibration_ref")))
    check(type(criterion["reference"]) is str and criterion["reference"].startswith("SYNTHETIC-")
          and len(criterion["reference"])<=100)
    check(type(expected_criteria_digest) is str and digest(criterion)==expected_criteria_digest)
    task=packet["task"]
    check(report["kind"]=="handover" and criterion["subject_id"]==report["subject_id"]
          and criterion["task_id"]==task["id"] and criterion["organization_id"]==task["organization_id"]
          and criterion["binding_digest"]==report["binding_digest"]
          and criterion["snapshot_digest"]==report["snapshot_digest"])
    check(criterion["observer_org_id"]!=task["organization_id"]
          and criterion["observer_id"] not in (task["owner_id"],packet["claim"]["recipient_id"]))
    start,end=criterion["window_start"],criterion["window_end"]
    check(epoch(start) and epoch(end) and start<=end)
    lower=mass(criterion["minimum_kg"]);upper=mass(criterion["maximum_kg"])
    limit=mass(criterion["max_uncertainty_kg"])
    check(0<lower<=upper)
    rows=[row for row in packet["evidence"] if row["id"]==criterion["measurement_id"]]
    if len(rows)!=1 or rows[0]["type"]!="MEASUREMENT":
        return result(report,criterion,"HOLD",["BOUND_MEASUREMENT_UNAVAILABLE"])
    raw=base64.b64decode(rows[0]["payload_b64"],validate=True)
    try:
        check(len(raw)<=MAX_MEASUREMENT_BYTES)
        m=json.loads(raw,object_pairs_hook=unique_pairs,parse_constant=lambda _:check(False))
        keys(m,"contract synthetic task_id organization_id observer_id observer_org_id instrument_id calibration_ref observed_at unit quality gross_kg tare_kg gross_uncertainty_kg tare_uncertainty_kg")
        check(m["contract"]==MEASUREMENT and m["synthetic"] is True and m["unit"]=="kg")
        check(all(m[k]==criterion[k] for k in ("task_id","organization_id","observer_id",
            "observer_org_id","instrument_id","calibration_ref")))
        check(epoch(m["observed_at"]) and start<=m["observed_at"]<=end)
        check(m["quality"] in ("SIMULATED_OK","SUSPECT","INVALID"))
        gross,tare,gu,tu=(mass(m[k]) for k in ("gross_kg","tare_kg",
                                               "gross_uncertainty_kg","tare_uncertainty_kg"))
        check(gross>=tare and gu<=gross and tu<=tare)
    except (ValueError,TypeError,KeyError,UnicodeError,RecursionError):
        return result(report,criterion,"HOLD",["MEASUREMENT_SCHEMA_OR_BINDING_INVALID"])
    if m["quality"]!="SIMULATED_OK":
        return result(report,criterion,"HOLD",["MEASUREMENT_QUALITY_NOT_ACCEPTABLE"])
    q=packet["claim"]["quantity"]
    if packet["claim"]["unit"]!="kg" or q is None:
        return result(report,criterion,"HOLD",["DECLARED_MASS_UNAVAILABLE"])
    try:
        declared=mass(str(q))
    except ValueError:
        return result(report,criterion,"HOLD",["DECLARED_MASS_PRECISION_NOT_QUALIFIED"])
    with localcontext() as ctx:
        ctx.prec=40
        net=gross-tare
        # Conservative sum of absolute uncertainties; no statistical or
        # calibration claim. Entire interval must meet the external bounds.
        u=gu+tu
        low=net-u;high=net+u
        reasons=[]
        if u>limit:
            reasons.append("UNCERTAINTY_EXCEEDS_CRITERION")
        if low<lower or high>upper:
            reasons.append("MEASURED_INTERVAL_OUTSIDE_CRITERION")
        if not low<=declared<=high:
            reasons.append("DECLARED_MASS_NOT_RECONCILED")
        return result(report,criterion,"HOLD" if reasons else "SYNTHETIC_CRITERIA_MATCH",reasons,
            net_kg=format(net,"f"),uncertainty_kg=format(u,"f"),
            interval_low_kg=format(low,"f"),interval_high_kg=format(high,"f"),
            declared_kg=format(declared,"f"))
