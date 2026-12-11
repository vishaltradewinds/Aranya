"""Synthetic dual-authority source-policy approval contract.

Reuses source policy and measurement evaluation. Authority trust is externally
pinned; there is no production identity registry, certificate validation,
persistent approval lifecycle, or grant of real-world authority.
"""
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from .commercial_attestation import canonical,hex64
from .commercial_field_criteria import identifier,epoch
from .commercial_measurement_source import evaluate_signed_mass
from .commercial_verify_worker import keys,check,digest

CONTRACT="ARANYA-SYNTHETIC-SOURCE-APPROVAL/1"
DOMAIN=b"ARANYA/commercial/synthetic-source-approval/v1\x00"
ROLES=("SOURCE_ENROLLMENT","CALIBRATION_REVIEW")

def approval_message(body):
    keys(body,"contract synthetic role authority_id key_id policy_digest issued_at expires_at")
    check(body["contract"]==CONTRACT and body["synthetic"] is True and body["role"] in ROLES)
    check(identifier(body["authority_id"]) and identifier(body["key_id"]) and hex64(body["policy_digest"]))
    check(epoch(body["issued_at"]) and epoch(body["expires_at"]) and body["issued_at"]<body["expires_at"])
    return DOMAIN+canonical(body)

def sign_approval(body,private_key):
    check(isinstance(private_key,Ed25519PrivateKey))
    return {"body":body,"signature_hex":private_key.sign(approval_message(body)).hex()}

def evaluate_governed_mass(packet,criterion,proof,policy,approvals,authorities,*,
        expected_criteria_digest,expected_policy_digest,expected_authority_digest,
        expected_event_id,now):
    # The relying party, not an envelope or signer, supplies pinned trust.
    check(epoch(now) and hex64(expected_authority_digest))
    check(type(authorities) is list and len(authorities)==2)
    check(digest(authorities)==expected_authority_digest)
    check(type(approvals) is list and len(approvals)==2)
    roles={}
    for authority in authorities:
        keys(authority,"role authority_id organization_id key_id public_key_hex scope_org_id valid_from valid_until revoked")
        check(authority["role"] in ROLES and authority["role"] not in roles)
        check(all(identifier(authority[k]) for k in ("authority_id","organization_id","key_id","scope_org_id")))
        check(hex64(authority["public_key_hex"]) and authority["revoked"] is False)
        check(authority["scope_org_id"]==policy["organization_id"])
        check(authority["organization_id"] not in (policy["organization_id"],policy["observer_org_id"]))
        check(authority["authority_id"]!=policy["observer_id"] and authority["key_id"]!=policy["key_id"]
              and authority["public_key_hex"]!=policy["public_key_hex"])
        check(epoch(authority["valid_from"]) and epoch(authority["valid_until"])
              and authority["valid_from"]<=now<authority["valid_until"])
        roles[authority["role"]]=authority
    check(set(roles)==set(ROLES))
    a,b=(roles[r] for r in ROLES)
    check(all(a[k]!=b[k] for k in ("authority_id","organization_id","key_id","public_key_hex")))
    check(hex64(expected_policy_digest) and digest(policy)==expected_policy_digest)
    seen=set()
    for envelope in approvals:
        keys(envelope,"body signature_hex")
        body=envelope["body"]
        msg=approval_message(body)
        role=body["role"]
        check(role not in seen)
        seen.add(role)
        authority=roles[role]
        check(body["authority_id"]==authority["authority_id"] and body["key_id"]==authority["key_id"]
              and body["policy_digest"]==expected_policy_digest)
        check(authority["valid_from"]<=body["issued_at"]<=now<body["expires_at"]<=authority["valid_until"])
        sig=envelope["signature_hex"]
        check(type(sig) is str and len(sig)==128 and hex64(sig[:64]) and hex64(sig[64:]))
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(authority["public_key_hex"])).verify(bytes.fromhex(sig),msg)
        except InvalidSignature:
            raise ValueError("Synthetic policy approval signature invalid") from None
    check(seen==set(ROLES))
    result=evaluate_signed_mass(packet,criterion,proof,policy,
        expected_criteria_digest=expected_criteria_digest,expected_policy_digest=expected_policy_digest,
        expected_event_id=expected_event_id,now=now)
    return {**result,"authority_policy_digest":expected_authority_digest,
        "source_policy_approval_digests":{e["body"]["role"]:digest(e) for e in approvals},
        "synthetic_dual_approval_verified":True,"independent_administration_verified":False,
        "calibration_record_authenticity_verified":False,"physical_outcome_verified":False,
        "production_authorized":False,"payable":False}
