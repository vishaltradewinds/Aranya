"""Synthetic signed documentary attestations, not statutory certification.

Trust policy, challenge, expected binding and snapshot digests are supplied
by the relying party from outside the envelope. No key persistence, trust
registry, nonce-consumption store, production signer or write authority.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from .commercial_verify_worker import verify,unique_pairs,keys,check

CONTRACT="ARANYA-COMMERCIAL-DOCUMENTARY-ATTESTATION/1"
DOMAIN=b"ARANYA/commercial/documentary-attestation/v1\x00"
MAX_TTL=300
MAX_PAYLOAD=4096
FALSE_FLAGS=("provenance_verified","historical_authority_verified",
             "physical_outcome_verified","payable","production_authorized")

def canonical(doc):
    return json.dumps(doc,sort_keys=True,separators=(",",":"),ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def ident(v):
    return type(v) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,100}",v) is not None

def hex64(v):
    return type(v) is str and re.fullmatch(r"[0-9a-f]{64}",v) is not None

def epoch(v):
    return type(v) is int and 0<=v<=253402300799

@dataclass(frozen=True)
class TrustPolicy:
    verifier_id:str
    key_id:str
    public_key_hex:str
    organization_id:str
    kinds:tuple[str,...]
    valid_from:int
    valid_until:int
    revoked:bool=False

@dataclass(frozen=True)
class ExpectedBinding:
    kind:str
    subject_id:str
    organization_id:str
    binding_digest:str
    snapshot_digest:str
    challenge:str

def fingerprint(public_key):
    return sha256(public_key.public_bytes(Encoding.Raw,PublicFormat.Raw)).hexdigest()

def valid_report(report):
    keys(report,"state kind subject_id evidence_count binding_digest snapshot_digest "+" ".join(FALSE_FLAGS))
    check(report["state"]=="DOCUMENTARY_INTEGRITY_MATCH" and report["kind"] in ("outcome","handover"))
    check(ident(report["subject_id"]) and type(report["evidence_count"]) is int and 1<=report["evidence_count"]<=8)
    check(hex64(report["binding_digest"]) and hex64(report["snapshot_digest"]))
    check(all(report[k] is False for k in FALSE_FLAGS))

def sign_documentary(packet,*,verifier_id,key_id,challenge,issued_at,expires_at,private_key):
    # Re-run the actual verifier; never sign a caller-provided success report.
    check(isinstance(private_key,Ed25519PrivateKey))
    check(ident(verifier_id) and ident(key_id) and hex64(challenge))
    check(epoch(issued_at) and epoch(expires_at) and 0<expires_at-issued_at<=MAX_TTL)
    report=verify(packet)
    valid_report(report)
    org=packet["task"]["organization_id"]
    check(ident(org))
    body={"contract":CONTRACT,"synthetic":True,"verifier_id":verifier_id,"key_id":key_id,
          "key_fingerprint":fingerprint(private_key.public_key()),"organization_id":org,
          "challenge":challenge,"issued_at":issued_at,"expires_at":expires_at,"report":report}
    raw=canonical(body)
    check(len(raw)<=MAX_PAYLOAD)
    return {"payload_hex":raw.hex(),"signature_hex":private_key.sign(DOMAIN+raw).hex()}

def verify_attestation(envelope,*,policy,expected,now):
    check(isinstance(policy,TrustPolicy) and isinstance(expected,ExpectedBinding))
    check(ident(policy.verifier_id) and ident(policy.key_id) and ident(policy.organization_id))
    check(hex64(policy.public_key_hex) and type(policy.revoked) is bool and not policy.revoked)
    check(type(policy.kinds) is tuple and bool(policy.kinds) and all(k in ("outcome","handover") for k in policy.kinds))
    check(epoch(now) and epoch(policy.valid_from) and epoch(policy.valid_until)
          and policy.valid_from<=now<policy.valid_until)
    check(expected.kind in policy.kinds and ident(expected.subject_id)
          and expected.organization_id==policy.organization_id)
    check(all(hex64(v) for v in (expected.binding_digest,expected.snapshot_digest,expected.challenge)))
    keys(envelope,"payload_hex signature_hex")
    raw_hex=envelope["payload_hex"];sig=envelope["signature_hex"]
    check(type(raw_hex) is str and 2<=len(raw_hex)<=2*MAX_PAYLOAD and len(raw_hex)%2==0
          and re.fullmatch(r"[0-9a-f]+",raw_hex) is not None)
    check(type(sig) is str and re.fullmatch(r"[0-9a-f]{128}",sig) is not None)
    raw=bytes.fromhex(raw_hex)
    public=Ed25519PublicKey.from_public_bytes(bytes.fromhex(policy.public_key_hex))
    try:
        public.verify(bytes.fromhex(sig),DOMAIN+raw)
    except InvalidSignature:
        raise ValueError("Documentary signature invalid") from None
    try:
        body=json.loads(raw,object_pairs_hook=unique_pairs,parse_constant=lambda _:check(False))
        keys(body,"contract synthetic verifier_id key_id key_fingerprint organization_id challenge issued_at expires_at report")
        check(canonical(body)==raw and body["contract"]==CONTRACT and body["synthetic"] is True)
        check(body["verifier_id"]==policy.verifier_id and body["key_id"]==policy.key_id
              and body["key_fingerprint"]==fingerprint(public))
        check(body["organization_id"]==expected.organization_id and body["challenge"]==expected.challenge)
        issued=body["issued_at"];expires=body["expires_at"]
        check(epoch(issued) and epoch(expires) and 0<expires-issued<=MAX_TTL)
        check(policy.valid_from<=issued<=now<expires<=policy.valid_until)
        report=body["report"]
        valid_report(report)
        check(report["kind"]==expected.kind and report["subject_id"]==expected.subject_id
              and report["binding_digest"]==expected.binding_digest and report["snapshot_digest"]==expected.snapshot_digest)
    except (TypeError,KeyError,OverflowError,RecursionError,UnicodeError):
        raise ValueError("Invalid attestation structure") from None
    return {"state":"SIGNED_DOCUMENTARY_INTEGRITY_MATCH","verifier_id":policy.verifier_id,
            "key_id":policy.key_id,"key_fingerprint":body["key_fingerprint"],
            "organization_id":expected.organization_id,"challenge":expected.challenge,
            "issued_at":issued,"expires_at":expires,"attestation_digest":sha256(raw).hexdigest(),
            "signature_verified":True,"supplied_trust_policy_checked":True,
            "nonce_consumed":False,"independent_administration_verified":False,
            "report":report,**{flag:False for flag in FALSE_FLAGS}}
