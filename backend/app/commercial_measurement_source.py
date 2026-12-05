"""Detached synthetic source signature and pinned calibration-policy checks.

The signature authenticates bytes against a supplied key, not a real instrument
or independent observer. No enrollment authority, calibration certificate
validation, trusted timestamp, persistent event consumption or hardware custody.
"""
import base64
import hashlib
import json
from decimal import localcontext
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from .commercial_attestation import canonical,hex64
from .commercial_field_criteria import evaluate_mass,identifier,epoch,mass,MEASUREMENT,MAX_MEASUREMENT_BYTES
from .commercial_verify_worker import digest,keys,check,unique_pairs

DOMAIN=b"ARANYA/commercial/synthetic-measurement-source/v1\x00"
CONTRACT="ARANYA-SYNTHETIC-SOURCE-POLICY/1"

def source_message(raw,key_id,event_id):
    check(type(raw) is bytes and 0<len(raw)<=MAX_MEASUREMENT_BYTES)
    check(identifier(key_id) and hex64(event_id))
    return DOMAIN+canonical({"key_id":key_id,"event_id":event_id,
        "measurement_sha256":hashlib.sha256(raw).hexdigest()})

def sign_measurement(raw,*,key_id,event_id,private_key):
    check(isinstance(private_key,Ed25519PrivateKey))
    return {"key_id":key_id,"event_id":event_id,
        "signature_hex":private_key.sign(source_message(raw,key_id,event_id)).hex()}

def evaluate_signed_mass(packet,criterion,proof,policy,*,expected_criteria_digest,
                         expected_policy_digest,expected_event_id,now):
    # Reuse existing integrity and numerical checks, not a parallel measurement model.
    assessment=evaluate_mass(packet,criterion,expected_criteria_digest=expected_criteria_digest)
    keys(policy,"contract synthetic key_id public_key_hex organization_id task_id observer_id observer_org_id instrument_id calibration_ref calibration_record_digest key_valid_from key_valid_until calibration_valid_from calibration_valid_until range_min_kg range_max_kg max_uncertainty_kg revoked")
    check(policy["contract"]==CONTRACT and policy["synthetic"] is True)
    check(hex64(expected_policy_digest) and digest(policy)==expected_policy_digest)
    check(hex64(policy["public_key_hex"]) and hex64(policy["calibration_record_digest"]))
    check(identifier(policy["key_id"]) and policy["revoked"] is False)
    check(all(policy[k]==criterion[k] for k in ("organization_id","task_id","observer_id",
        "observer_org_id","instrument_id","calibration_ref")))
    kstart,kend,cstart,cend=(policy[k] for k in ("key_valid_from","key_valid_until",
        "calibration_valid_from","calibration_valid_until"))
    check(all(epoch(v) for v in (now,kstart,kend,cstart,cend)))
    check(kstart<=now<kend and cstart<cend)
    low=mass(policy["range_min_kg"]);high=mass(policy["range_max_kg"])
    cap=mass(policy["max_uncertainty_kg"])
    check(low<high)
    keys(proof,"key_id event_id signature_hex")
    check(proof["key_id"]==policy["key_id"] and hex64(expected_event_id)
          and proof["event_id"]==expected_event_id)
    sig=proof["signature_hex"]
    check(type(sig) is str and len(sig)==128 and hex64(sig[:64]) and hex64(sig[64:]))
    rows=[r for r in packet["evidence"] if r["id"]==criterion["measurement_id"] and r["type"]=="MEASUREMENT"]
    check(len(rows)==1)
    raw=base64.b64decode(rows[0]["payload_b64"],validate=True)
    try:
        public=Ed25519PublicKey.from_public_bytes(bytes.fromhex(policy["public_key_hex"]))
        public.verify(bytes.fromhex(sig),source_message(raw,proof["key_id"],proof["event_id"]))
    except InvalidSignature:
        raise ValueError("Synthetic measurement signature invalid") from None
    reasons=list(assessment["reason_codes"])
    try:
        m=json.loads(raw,object_pairs_hook=unique_pairs,parse_constant=lambda _:check(False))
        check(m["contract"]==MEASUREMENT and m["synthetic"] is True)
        observed=m["observed_at"]
        check(epoch(observed) and observed<=now and kstart<=observed<kend)
        if not cstart<=observed<cend:
            reasons.append("CALIBRATION_WINDOW_NOT_QUALIFIED")
        gross,tare,gu,tu=(mass(m[k]) for k in ("gross_kg","tare_kg","gross_uncertainty_kg","tare_uncertainty_kg"))
        with localcontext() as ctx:
            ctx.prec=40
            if not (low<=gross-gu<=gross+gu<=high and low<=tare-tu<=tare+tu<=high):
                reasons.append("INSTRUMENT_RANGE_NOT_QUALIFIED")
            if gu>cap or tu>cap:
                reasons.append("INSTRUMENT_UNCERTAINTY_NOT_QUALIFIED")
    except (ValueError,TypeError,KeyError,UnicodeError,RecursionError):
        reasons.append("SOURCE_MEASUREMENT_NOT_QUALIFIED")
    reasons=list(dict.fromkeys(reasons))
    return {**assessment,"state":"HOLD" if reasons else "SYNTHETIC_SIGNED_CRITERIA_MATCH",
        "reason_codes":reasons,"source_signature_verified":True,
        "supplied_source_policy_checked":True,"source_policy_digest":expected_policy_digest,
        "source_event_id":expected_event_id,"calibration_record_digest":policy["calibration_record_digest"],
        "calibration_record_authenticity_verified":False,"event_consumed":False,
        "independent_administration_verified":False}
