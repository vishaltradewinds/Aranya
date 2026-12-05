import base64
import copy
import hashlib
import pytest
from app.commercial_verify_worker import verify,digest,unique_pairs

def packet(kind):
    raw=b"synthetic measurement"
    h=hashlib.sha256(raw).hexdigest()
    t={"id":"t","journey_id":"j","owner_id":"owner","organization_id":"a",
       "stakeholder_id":"owner","required_types":["DOCUMENT"],"state":"EVIDENCE_PENDING"}
    e={"id":"e","task_id":"t","owner_id":"owner","organization_id":"a","type":"DOCUMENT",
       "content_hash":h,"payload_b64":base64.b64encode(raw).decode(),
       "registry":{"id":"e","entity_id":"t","captured_by":"owner","evidence_type":"DOCUMENT",
                   "content_hash":h,"size_bytes":len(raw),"storage_status":"DB_STORED"}}
    m={"version":2,"task_id":"t","organization_id":"a","owner_id":"owner",
       "required_types":["DOCUMENT"],"items":[{"id":"e","type":"DOCUMENT","sha256":h,"bytes":len(raw)}]}
    if kind=="outcome":
        c={"id":"o","task_id":"t","outcome_type":"SERVICE","notes":"claim","evidence_id":"e",
           "state":"DOCUMENTED","manifest_digest":digest(m)}
        r={"outcome_id":"o","task_id":"t","evidence_id":"e","reviewer_id":"reviewer","reviewer_org_id":"b",
           "authority_ref":"fixture","content_hash":h,"note":"document checked",
           "outcome_digest":digest({"version":2,"outcome_id":"o","task_id":"t","outcome_type":"SERVICE",
                                    "notes":"claim","manifest_digest":digest(m)})}
    else:
        p={"version":1,"handover_id":"h","task_id":"t","journey_id":"j","organization_id":"a",
           "sender_id":"owner","recipient_id":"receiver","quantity":2.0,"unit":"kg","notes":"terms","evidence":m}
        c={"id":"h","task_id":"t","sender_id":"owner","recipient_id":"receiver","organization_id":"a",
           "journey_id":"j","evidence_id":"e","quantity":2.0,"unit":"kg","notes":"terms","state":"ACCEPTED",
           "accepted_by":"receiver","packet":p,"packet_digest":digest(p)}
        r={"handover_id":"h","recipient_id":"receiver","packet_digest":digest(p),"note":"received"}
    return {"version":1,"synthetic":True,"kind":kind,"task":t,"manifest":m,"evidence":[e],"claim":c,"receipt":r}

@pytest.mark.parametrize("kind",["outcome","handover"])
def test_integrity_worker_only_reports_documentary_match(kind):
    report=verify(packet(kind))
    assert report["state"]=="DOCUMENTARY_INTEGRITY_MATCH"
    assert not any(report[k] for k in ("provenance_verified","historical_authority_verified",
        "physical_outcome_verified","payable","production_authorized"))

@pytest.mark.parametrize("kind",["outcome","handover"])
@pytest.mark.parametrize("mutation",[
    lambda p:p.update(synthetic=False),
    lambda p:p["evidence"][0].update(payload_b64="YWJj"),
    lambda p:p["evidence"][0]["registry"].update(size_bytes=0),
    lambda p:p["evidence"][0].update(organization_id="foreign"),
    lambda p:p["manifest"].update(required_types=[]),
    lambda p:p["task"].update(required_types=["PHOTO"]),
    lambda p:p["evidence"].append(copy.deepcopy(p["evidence"][0])),
    lambda p:p["claim"].update(notes="modified"),
    lambda p:p["task"].update(state="COMPLETED"),
    lambda p:p["receipt"].update(**{("outcome_digest" if p["kind"]=="outcome" else "packet_digest"):"0"*64}),
])
def test_worker_rejects_substitution(kind,mutation):
    p=packet(kind);mutation(p)
    with pytest.raises(ValueError):
        verify(p)

def test_worker_rejects_duplicate_json_keys():
    with pytest.raises(ValueError):
        unique_pairs([("kind","outcome"),("kind","handover")])


# Signed documentary attestation uses the same canonical outcome/handover fixtures.
from dataclasses import replace
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from app.commercial_attestation import (TrustPolicy,ExpectedBinding,sign_documentary,
    verify_attestation,DOMAIN,canonical)

def attestation_fixture(kind):
    p=packet(kind)
    key=Ed25519PrivateKey.generate()
    report=verify(p)
    policy=TrustPolicy("verifier-1","key-1",key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex(),
                      "a",(kind,),100,500)
    expected=ExpectedBinding(kind,report["subject_id"],"a",report["binding_digest"],
                            report["snapshot_digest"],"a"*64)
    env=sign_documentary(p,verifier_id=policy.verifier_id,key_id=policy.key_id,
        challenge=expected.challenge,issued_at=200,expires_at=300,private_key=key)
    return p,key,policy,expected,env

@pytest.mark.parametrize("kind",["outcome","handover"])
def test_signed_attestation_limits_authority(kind):
    _,_,policy,expected,env=attestation_fixture(kind)
    result=verify_attestation(env,policy=policy,expected=expected,now=250)
    assert result["state"]=="SIGNED_DOCUMENTARY_INTEGRITY_MATCH"
    assert result["signature_verified"] and result["supplied_trust_policy_checked"]
    assert not any(result[k] for k in ("nonce_consumed","independent_administration_verified",
        "provenance_verified","historical_authority_verified","physical_outcome_verified","payable","production_authorized"))

@pytest.mark.parametrize("changes",[
    {"revoked":True},{"valid_from":201},{"valid_until":299},{"verifier_id":"other"},
    {"key_id":"other"},{"organization_id":"foreign"},{"kinds":("handover",)},
    {"public_key_hex":"00"*32},
])
def test_attestation_rejects_untrusted_policy(changes):
    _,_,policy,expected,env=attestation_fixture("outcome")
    with pytest.raises(ValueError):
        verify_attestation(env,policy=replace(policy,**changes),expected=expected,now=250)

@pytest.mark.parametrize("changes",[
    {"challenge":"b"*64},{"subject_id":"other"},{"binding_digest":"0"*64},
    {"snapshot_digest":"0"*64},{"organization_id":"foreign"},{"kind":"handover"},
])
def test_attestation_rejects_wrong_expected_binding(changes):
    _,_,policy,expected,env=attestation_fixture("outcome")
    with pytest.raises(ValueError):
        verify_attestation(env,policy=policy,expected=replace(expected,**changes),now=250)

@pytest.mark.parametrize("now",[199,300,500,True])
def test_attestation_rejects_invalid_time(now):
    _,_,policy,expected,env=attestation_fixture("outcome")
    with pytest.raises(ValueError):
        verify_attestation(env,policy=policy,expected=expected,now=now)

def test_attestation_rejects_tampered_signature_and_domain():
    _,key,policy,expected,env=attestation_fixture("outcome")
    raw=bytes.fromhex(env["payload_hex"])
    for sig in ("00"*64,key.sign(b"another-domain"+raw).hex()):
        with pytest.raises(ValueError):
            verify_attestation({**env,"signature_hex":sig},policy=policy,expected=expected,now=250)

@pytest.mark.parametrize("flag",["physical_outcome_verified","payable","production_authorized",
                               "provenance_verified","historical_authority_verified"])
def test_even_valid_signature_cannot_expand_authority(flag):
    import json
    _,key,policy,expected,env=attestation_fixture("outcome")
    body=json.loads(bytes.fromhex(env["payload_hex"]))
    body["report"][flag]=True
    raw=canonical(body)
    with pytest.raises(ValueError):
        verify_attestation({"payload_hex":raw.hex(),"signature_hex":key.sign(DOMAIN+raw).hex()},
                           policy=policy,expected=expected,now=250)

def test_signer_rechecks_packet_not_supplied_report():
    p,key,policy,expected,_=attestation_fixture("outcome")
    p["evidence"][0]["payload_b64"]="Zm9yZ2Vk"
    with pytest.raises(ValueError):
        sign_documentary(p,verifier_id=policy.verifier_id,key_id=policy.key_id,
            challenge=expected.challenge,issued_at=200,expires_at=300,private_key=key)

def test_attestation_key_rotation_requires_current_external_policy():
    p,key,policy,expected,old=attestation_fixture("outcome")
    new=Ed25519PrivateKey.generate()
    next_policy=replace(policy,key_id="key-2",public_key_hex=new.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex())
    fresh=sign_documentary(p,verifier_id=policy.verifier_id,key_id="key-2",
        challenge=expected.challenge,issued_at=200,expires_at=300,private_key=new)
    assert verify_attestation(fresh,policy=next_policy,expected=expected,now=250)["key_id"]=="key-2"
    with pytest.raises(ValueError):
        verify_attestation(old,policy=next_policy,expected=expected,now=250)


# Field qualification is not a documentary or signing authority escalation.
from app.commercial_field_criteria import evaluate_mass,CONTRACT,MEASUREMENT

def mass_fixture(changes=None,policy_changes=None):
    import json
    p=packet("handover")
    m={"contract":MEASUREMENT,"synthetic":True,"task_id":"t","organization_id":"a",
       "observer_id":"observer","observer_org_id":"independent-fixture","instrument_id":"scale-1",
       "calibration_ref":"SYNTHETIC-cal-1","observed_at":150,"unit":"kg","quality":"SIMULATED_OK",
       "gross_kg":"3.000","tare_kg":"1.000","gross_uncertainty_kg":"0.010","tare_uncertainty_kg":"0.010"}
    m.update(changes or {})
    raw=json.dumps(m).encode()
    h=hashlib.sha256(raw).hexdigest()
    row=p["evidence"][0]
    row.update(type="MEASUREMENT",content_hash=h,payload_b64=base64.b64encode(raw).decode())
    row["registry"].update(evidence_type="MEASUREMENT",content_hash=h,size_bytes=len(raw))
    p["task"]["required_types"]=["MEASUREMENT"]
    p["manifest"]["required_types"]=["MEASUREMENT"]
    p["manifest"]["items"]=[{"id":"e","type":"MEASUREMENT","sha256":h,"bytes":len(raw)}]
    p["claim"]["packet"]["evidence"]=p["manifest"]
    d=digest(p["claim"]["packet"])
    p["claim"]["packet_digest"]=p["receipt"]["packet_digest"]=d
    c={"contract":CONTRACT,"synthetic":True,"criterion_id":"fixture-mass","version":1,
       "reference":"SYNTHETIC-fixture-criteria","subject_id":"h","task_id":"t","organization_id":"a",
       "binding_digest":d,"snapshot_digest":digest(p),"measurement_id":"e","observer_id":"observer",
       "observer_org_id":"independent-fixture","instrument_id":"scale-1","calibration_ref":"SYNTHETIC-cal-1",
       "window_start":100,"window_end":200,"minimum_kg":"1.950","maximum_kg":"2.050",
       "max_uncertainty_kg":"0.030"}
    c.update(policy_changes or {})
    return p,c

def test_synthetic_mass_match_never_asserts_physical_authority():
    p,c=mass_fixture()
    r=evaluate_mass(p,c,expected_criteria_digest=digest(c))
    assert r["state"]=="SYNTHETIC_CRITERIA_MATCH" and r["reason_codes"]==[]
    assert (r["net_kg"],r["uncertainty_kg"],r["interval_low_kg"],r["interval_high_kg"])==("2.000","0.020","1.980","2.020")
    assert not any(r[k] for k in ("source_provenance_verified","observer_authority_verified",
        "instrument_calibration_verified","physical_outcome_verified","statutory_authorized","payable","production_authorized"))

@pytest.mark.parametrize("changes,reason",[
    ({"gross_kg":"3.100"},"DECLARED_MASS_NOT_RECONCILED"),
    ({"gross_uncertainty_kg":"0.050"},"UNCERTAINTY_EXCEEDS_CRITERION"),
    ({"quality":"SUSPECT"},"MEASUREMENT_QUALITY_NOT_ACCEPTABLE"),
    ({"quality":"INVALID"},"MEASUREMENT_QUALITY_NOT_ACCEPTABLE"),
    ({"observed_at":201},"MEASUREMENT_SCHEMA_OR_BINDING_INVALID"),
    ({"observer_id":"owner"},"MEASUREMENT_SCHEMA_OR_BINDING_INVALID"),
    ({"instrument_id":"unbound"},"MEASUREMENT_SCHEMA_OR_BINDING_INVALID"),
    ({"calibration_ref":"unbound"},"MEASUREMENT_SCHEMA_OR_BINDING_INVALID"),
    ({"gross_kg":"NaN"},"MEASUREMENT_SCHEMA_OR_BINDING_INVALID"),
    ({"gross_kg":"1e3"},"MEASUREMENT_SCHEMA_OR_BINDING_INVALID"),
    ({"gross_kg":3.0},"MEASUREMENT_SCHEMA_OR_BINDING_INVALID"),
    ({"gross_kg":"0.500"},"MEASUREMENT_SCHEMA_OR_BINDING_INVALID"),
    ({"unit":"g"},"MEASUREMENT_SCHEMA_OR_BINDING_INVALID"),
    ({"synthetic":False},"MEASUREMENT_SCHEMA_OR_BINDING_INVALID"),
])
def test_synthetic_mass_invalid_input_held(changes,reason):
    p,c=mass_fixture(changes)
    r=evaluate_mass(p,c,expected_criteria_digest=digest(c))
    assert r["state"]=="HOLD" and reason in r["reason_codes"] and not r["payable"]

@pytest.mark.parametrize("changes",[
    {"observer_id":"receiver"},{"observer_org_id":"a"},{"subject_id":"other"},
    {"binding_digest":"0"*64},{"snapshot_digest":"0"*64},{"synthetic":False},
    {"minimum_kg":"3"},{"max_uncertainty_kg":"-1"},{"window_start":201},
])
def test_mass_criterion_rejects_wrong_scope_or_invalid_policy(changes):
    p,c=mass_fixture(policy_changes=changes)
    with pytest.raises(ValueError):
        evaluate_mass(p,c,expected_criteria_digest=digest(c))

def test_mass_criterion_cannot_substitute_thresholds():
    p,c=mass_fixture()
    pinned=digest(c)
    c["maximum_kg"]="3"
    with pytest.raises(ValueError):
        evaluate_mass(p,c,expected_criteria_digest=pinned)

def test_mass_missing_bound_measurement_is_held():
    p,c=mass_fixture(policy_changes={"measurement_id":"absent"})
    r=evaluate_mass(p,c,expected_criteria_digest=digest(c))
    assert r["state"]=="HOLD" and r["reason_codes"]==["BOUND_MEASUREMENT_UNAVAILABLE"]


from app.commercial_measurement_source import evaluate_signed_mass,sign_measurement,CONTRACT as SOURCE_CONTRACT

def signed_mass_fixture(changes=None,policy_changes=None):
    p,c=mass_fixture(changes)
    key=Ed25519PrivateKey.generate()
    raw=base64.b64decode(p["evidence"][0]["payload_b64"])
    policy={"contract":SOURCE_CONTRACT,"synthetic":True,"key_id":"source-1",
        "public_key_hex":key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex(),
        **{k:c[k] for k in ("organization_id","task_id","observer_id","observer_org_id","instrument_id","calibration_ref")},
        "calibration_record_digest":"a"*64,"key_valid_from":100,"key_valid_until":300,
        "calibration_valid_from":100,"calibration_valid_until":200,
        "range_min_kg":"0","range_max_kg":"5","max_uncertainty_kg":"0.020","revoked":False}
    policy.update(policy_changes or {})
    proof=sign_measurement(raw,key_id="source-1",event_id="b"*64,private_key=key)
    return p,c,proof,policy

def signed_mass(p,c,proof,policy,**kw):
    return evaluate_signed_mass(p,c,proof,policy,expected_criteria_digest=digest(c),
        expected_policy_digest=kw.get("pin",digest(policy)),expected_event_id=kw.get("event","b"*64),now=kw.get("now",175))

def test_signed_mass_source_is_not_calibration_or_physical_certification():
    p,c,proof,policy=signed_mass_fixture()
    r=signed_mass(p,c,proof,policy)
    assert r["state"]=="SYNTHETIC_SIGNED_CRITERIA_MATCH" and r["source_signature_verified"]
    assert not any(r[k] for k in ("source_provenance_verified","observer_authority_verified",
        "instrument_calibration_verified","calibration_record_authenticity_verified",
        "physical_outcome_verified","event_consumed","payable","production_authorized"))
    assert signed_mass(p,c,proof,policy)==r  # stateless repeat verification, no replay ledger

@pytest.mark.parametrize("change",[
    {"revoked":True},{"key_id":"other"},{"public_key_hex":"00"*32},
    {"instrument_id":"other"},{"observer_id":"other"},{"observer_org_id":"a"},
    {"organization_id":"foreign"},{"task_id":"foreign"},{"calibration_ref":"other"},
    {"key_valid_until":175},{"synthetic":False},{"calibration_record_digest":"bad"},
])
def test_signed_mass_rejects_untrusted_source_policy(change):
    p,c,proof,policy=signed_mass_fixture(policy_changes=change)
    with pytest.raises(ValueError):
        signed_mass(p,c,proof,policy)

@pytest.mark.parametrize("change,reason",[
    ({"calibration_valid_until":150},"CALIBRATION_WINDOW_NOT_QUALIFIED"),
    ({"range_max_kg":"3"},"INSTRUMENT_RANGE_NOT_QUALIFIED"),
    ({"max_uncertainty_kg":"0.005"},"INSTRUMENT_UNCERTAINTY_NOT_QUALIFIED"),
    ({"key_valid_from":151},"SOURCE_MEASUREMENT_NOT_QUALIFIED"),
])
def test_signed_mass_policy_holds_unqualified_measurement(change,reason):
    p,c,proof,policy=signed_mass_fixture(policy_changes=change)
    r=signed_mass(p,c,proof,policy)
    assert r["state"]=="HOLD" and reason in r["reason_codes"]

def test_signed_mass_rejects_proof_and_policy_substitution():
    p,c,proof,policy=signed_mass_fixture()
    for bad in ({**proof,"signature_hex":"0"*128},{**proof,"event_id":"c"*64},
                {**proof,"key_id":"forged"}):
        with pytest.raises(ValueError):
            signed_mass(p,c,bad,policy)
    with pytest.raises(ValueError):
        signed_mass(p,c,proof,policy,event="c"*64)
    with pytest.raises(ValueError):
        signed_mass(p,c,proof,policy,pin="0"*64)
    altered,criteria=mass_fixture({"gross_kg":"3.001"})
    with pytest.raises(ValueError):
        signed_mass(altered,criteria,proof,policy)


from app.commercial_source_governance import (CONTRACT as APPROVAL_CONTRACT,
    ROLES as APPROVAL_ROLES,sign_approval,evaluate_governed_mass)

def governed_fixture():
    p,c,proof,policy=signed_mass_fixture()
    authorities=[];approvals=[]
    for i,role in enumerate(APPROVAL_ROLES):
        key=Ed25519PrivateKey.generate()
        authority={"role":role,"authority_id":f"authority-{i}","organization_id":f"approval-org-{i}",
            "key_id":f"approval-key-{i}","public_key_hex":key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex(),
            "scope_org_id":policy["organization_id"],"valid_from":100,"valid_until":250,"revoked":False}
        body={"contract":APPROVAL_CONTRACT,"synthetic":True,"role":role,"authority_id":authority["authority_id"],
            "key_id":authority["key_id"],"policy_digest":digest(policy),"issued_at":120,"expires_at":200}
        authorities.append(authority);approvals.append(sign_approval(body,key))
    return p,c,proof,policy,approvals,authorities

def governed(data,*,now=175,pin=None):
    p,c,proof,policy,approvals,authorities=data
    return evaluate_governed_mass(p,c,proof,policy,approvals,authorities,
        expected_criteria_digest=digest(c),expected_policy_digest=digest(policy),
        expected_authority_digest=digest(authorities) if pin is None else pin,
        expected_event_id="b"*64,now=now)

def test_governed_source_requires_two_exact_approvals_without_certifying_physical_outcome():
    data=governed_fixture()
    r=governed(data)
    assert r["state"]=="SYNTHETIC_SIGNED_CRITERIA_MATCH"
    assert r["synthetic_dual_approval_verified"] and set(r["source_policy_approval_digests"])==set(APPROVAL_ROLES)
    assert not any(r[k] for k in ("independent_administration_verified","calibration_record_authenticity_verified",
        "physical_outcome_verified","production_authorized","payable"))

@pytest.mark.parametrize("change",[
    {"revoked":True},{"scope_org_id":"foreign"},{"organization_id":"a"},
    {"organization_id":"independent-fixture"},{"valid_until":175},{"public_key_hex":"0"*64},
    {"key_id":"source-1"},
])
def test_governed_source_denies_untrusted_authority(change):
    data=governed_fixture()
    data[5][0].update(change)
    with pytest.raises(ValueError):
        governed(data)

@pytest.mark.parametrize("field",["authority_id","organization_id","key_id","public_key_hex","role"])
def test_governed_source_rejects_collapsed_authority(field):
    data=governed_fixture()
    data[5][1][field]=data[5][0][field]
    with pytest.raises(ValueError):
        governed(data)

@pytest.mark.parametrize("mutation",[
    lambda d:d[4].pop(),
    lambda d:d[4].__setitem__(1,d[4][0]),
    lambda d:d[4][0].update(signature_hex="0"*128),
    lambda d:d[4][0]["body"].update(policy_digest="0"*64),
    lambda d:d[3].update(range_max_kg="6"),
    lambda d:d[5][0].update(public_key_hex=d[3]["public_key_hex"]),
])
def test_governed_source_rejects_substituted_approval_or_source_policy(mutation):
    data=governed_fixture()
    mutation(data)
    with pytest.raises(ValueError):
        governed(data)

def test_governed_source_rejects_expired_approval_and_wrong_external_pin():
    data=governed_fixture()
    for now,pin in ((200,None),(175,"0"*64),(119,None)):
        with pytest.raises(ValueError):
            governed(data,now=now,pin=pin)
