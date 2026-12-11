"""OSI-01 shared offline institutional source contract.

Design fixtures only. A discovered source is not a trusted publisher or an
authorized connection. No database, endpoint, network access or live import.
"""
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from hashlib import sha256
from types import MappingProxyType
import json
import re

CONTRACT = "ARANYA-INSTITUTIONAL-FIXTURE/2"
AUTHORITY_CONTRACT = "ARANYA-INSTITUTIONAL-FIXTURE-AUTHORITY/1"
MAX_BYTES = 65536
MAX_HISTORY = 100

@dataclass(frozen=True)
class Source:
    label: str
    owner: str
    domain: str
    record_type: str

SOURCES = MappingProxyType({
    "INT-01": Source("FSI / FAMS / Van Agni", "FSI and state forest authority", "forest", "fire-observation"),
    "INT-02": Source("Forest hierarchy and GIS", "State forest authority", "forest", "jurisdiction-reference"),
    "INT-03": Source("SACHET", "Authorized warning agency", "forest", "warning-reference"),
    "INT-04": Source("M-STrIPES", "NTCA / WII and state authority", "forest", "wildlife-reference"),
    "INT-05": Source("CAMPA / e-Green Watch / Digital APO", "CAMPA and state authority", "forest", "restoration-reference"),
    "INT-06": Source("Anavaran / FOMS", "FSI and state authority", "forest", "change-reference"),
    "INT-07": Source("PARIVESH", "MoEFCC and competent authority", "forest", "clearance-reference"),
    "INT-08": Source("NTPS / IFPMS", "Competent transit and trading authority", "economy", "produce-reference"),
    "INT-09": Source("MFP federation / TRIFED / VDVK", "Authorized community institution", "economy", "procurement-reference"),
    "INT-10": Source("RupayKg / CCTS", "Authorized evidence custodian", "exchange", "ecological-reference"),
})

# Fictional publisher namespaces, not official identifiers or approved APIs.
NAMESPACES = MappingProxyType({
    "SYN-FSI-NRT": "INT-01", "SYN-MP-FAMS": "INT-01", "SYN-VAN-AGNI": "INT-01",
    "SYN-MP-GIS": "INT-02", "SYN-CG-GIS": "INT-02",
    "SYN-SACHET": "INT-03", "SYN-MSTRIPES": "INT-04",
    "SYN-CAMPA": "INT-05", "SYN-EGREENWATCH": "INT-05", "SYN-DIGITAL-APO": "INT-05",
    "SYN-ANAVARAN": "INT-06", "SYN-MP-FOMS": "INT-06",
    "SYN-PARIVESH": "INT-07", "SYN-NTPS": "INT-08", "SYN-MP-IFPMS": "INT-08",
    "SYN-MP-MFP": "INT-09", "SYN-CG-MFP": "INT-09", "SYN-TRIFED": "INT-09",
})
PURPOSES = frozenset(("FIXTURE_IMPORT", "FIXTURE_REVIEW"))

def catalog():
    return {"contract": CONTRACT, "sources": [
        {"source": key, **asdict(value), "status": "DISCOVERED_NOT_AUTHORIZED",
         "live_access": False, "writeback": False}
        for key, value in SOURCES.items()
    ], "namespaces": [{"namespace": k, "source": v, "official": False} for k, v in NAMESPACES.items()],
        "production_authorized": False}

def _synthetic(value):
    return type(value) is str and re.fullmatch(r"SYN-[A-Za-z0-9_-]{1,48}", value) is not None

def _hash(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None

def _time(value):
    if type(value) is not str or len(value) > 40 or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})", value
    ):
        raise ValueError("Explicit ISO timestamp and timezone required")
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)

def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True, allow_nan=False).encode("ascii")).hexdigest()

@dataclass(frozen=True)
class Receipt:
    source: str
    namespace: str
    domain: str
    record_type: str
    organization: str
    jurisdiction: str
    boundary_version: str
    policy_version: str
    reference: str | None
    revision: int
    supersedes: str | None
    observed_at: str
    received_at: str
    payload_sha256: str

    @property
    def identity(self):
        # Association/scope is not a global source event identity.
        return (self.source, self.namespace, self.domain, self.record_type, self.organization,
                self.jurisdiction, self.reference)

    @property
    def content_sha256(self):
        data = asdict(self)
        del data["received_at"]
        return _digest({"contract": CONTRACT, **data})

    @property
    def receipt_sha256(self):
        return _digest({"contract": CONTRACT, **asdict(self)})

def _validate(receipt):
    if type(receipt) is not Receipt:
        raise ValueError("Invalid fixture receipt")
    if type(receipt.source) is not str or receipt.source not in SOURCES:
        raise ValueError("Unknown source")
    if type(receipt.namespace) is not str or NAMESPACES.get(receipt.namespace) != receipt.source:
        raise ValueError("Unknown or mismatched fictional publisher namespace")
    source = SOURCES[receipt.source]
    if source.domain == "exchange" or (receipt.domain, receipt.record_type) != (source.domain, source.record_type):
        raise ValueError("Domain mismatch or conditional exchange held")
    if not all(_synthetic(v) for v in (receipt.organization, receipt.jurisdiction,
                                      receipt.boundary_version, receipt.policy_version)):
        raise ValueError("Only fictional scoped context accepted")
    if receipt.reference is not None and not _synthetic(receipt.reference):
        raise ValueError("Only fictional reference accepted")
    if type(receipt.revision) is not int or not 1 <= receipt.revision <= 1000000:
        raise ValueError("Invalid revision")
    if (receipt.revision == 1 and receipt.supersedes is not None) or (
        receipt.revision > 1 and not _hash(receipt.supersedes)
    ):
        raise ValueError("Explicit predecessor required")
    if not _hash(receipt.payload_sha256) or _time(receipt.observed_at) > _time(receipt.received_at):
        raise ValueError("Invalid digest or chronology")
    return receipt

def prepare_fixture(raw, *, source, namespace, domain, record_type, organization, jurisdiction,
                    boundary_version, policy_version, reference, revision, supersedes,
                    observed_at, received_at, simulated):
    if simulated is not True or type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Bounded synthetic bytes required")
    return _validate(Receipt(source, namespace, domain, record_type, organization, jurisdiction,
                             boundary_version, policy_version, reference, revision,
                             supersedes, observed_at, received_at, sha256(raw).hexdigest()))

def classify_fixture(receipt, history=()):
    """Pure classification over trusted test history, not a transactional store.

    History must be from the same synthetic scope and previously accepted
    contiguous chain. Never supply untrusted request data as history.
    """
    _validate(receipt)
    if type(history) is not tuple or len(history) > MAX_HISTORY:
        raise ValueError("Bounded fixture history required")
    for item in history:
        _validate(item)
        if item.identity != receipt.identity or item.reference is None:
            raise ValueError("History scope mismatch")
    if any(item.revision != i + 1 or item.supersedes != (
        None if i == 0 else history[i-1].receipt_sha256
    ) or (i and _time(item.received_at) < _time(history[i-1].received_at))
           for i, item in enumerate(history)):
        raise ValueError("Invalid fixture history chain")
    matched = None
    if receipt.reference is None:
        status = "QUARANTINE_MISSING_REFERENCE"
    elif receipt.revision <= len(history):
        original = history[receipt.revision - 1]
        if receipt.content_sha256 == original.content_sha256:
            status, matched = "EXACT_REPLAY", original.receipt_sha256
        else:
            status = "QUARANTINE_REVISION_CONFLICT"
    elif receipt.revision != len(history) + 1:
        status = "QUARANTINE_REVISION_GAP"
    elif history and (receipt.supersedes != history[-1].receipt_sha256 or
                      _time(receipt.received_at) < _time(history[-1].received_at)):
        status = "QUARANTINE_PREDECESSOR_CONFLICT"
    else:
        status = "NEW_FIXTURE" if not history else "CORRECTION_FIXTURE_REVIEW"
    return {"contract": CONTRACT, "status": status,
            "receipt_sha256": receipt.receipt_sha256, "matched_receipt_sha256": matched,
            "payload_sha256": receipt.payload_sha256,
            "simulated": True, "persisted": False, "official_source_verified": False,
            "jurisdiction_verified": False, "live_access_authorized": False,
            "external_transfer_authorized": False, "writeback_authorized": False,
            "production_authorized": False}

@dataclass(frozen=True)
class FixtureGrant:
    grant_id: str
    actor: str
    organization: str
    jurisdiction: str
    source: str
    namespace: str
    domain: str
    record_type: str
    boundary_version: str
    policy_version: str
    purpose: str
    valid_from: str
    valid_until: str
    revoked: bool

    @property
    def sha256(self):
        return _digest({"contract": AUTHORITY_CONTRACT, **asdict(self)})

def governed_fixture(receipt, history=(), *, grant, expected_grant_sha256, actor, purpose, now):
    """A relying-party-pinned fictional grant, never a caller-issued permission.

    The grant, digest, actor and clock must be supplied by a trusted test
    harness. No real identity, DB grant lookup, durable custody or atomic
    revocation is implied. Never expose this function as a request endpoint.
    """
    _validate(receipt)
    if type(grant) is not FixtureGrant or not _hash(expected_grant_sha256):
        raise ValueError("Explicit pinned grant required")
    if not all(_synthetic(x) for x in (grant.grant_id, grant.actor, actor)):
        raise ValueError("Fictional actor and grant required")
    if type(purpose) is not str or purpose not in PURPOSES or grant.purpose != purpose:
        raise ValueError("Purpose not granted")
    if grant.actor != actor or grant.revoked is not False:
        raise ValueError("Actor mismatch or revoked grant")
    fields = ("organization", "jurisdiction", "source", "namespace", "domain",
              "record_type", "boundary_version", "policy_version")
    if any(getattr(grant, field) != getattr(receipt, field) for field in fields):
        raise ValueError("Grant scope mismatch")
    if grant.sha256 != expected_grant_sha256:
        raise ValueError("Grant pin mismatch")
    instant = _time(now)
    if not (_time(grant.valid_from) <= instant < _time(grant.valid_until)):
        raise ValueError("Grant not current")
    if _time(receipt.received_at) > instant:
        raise ValueError("Future receipt")
    if type(history) is not tuple or len(history) > MAX_HISTORY:
        raise ValueError("Bounded fixture history required")
    if any(_time(_validate(item).received_at) > instant for item in history):
        raise ValueError("Future history")
    result = classify_fixture(receipt, history)
    decision = {"contract": AUTHORITY_CONTRACT, "actor": actor,
                "purpose": purpose, "grant_sha256": expected_grant_sha256,
                "evaluated_at": now, "classification_sha256": _digest(result)}
    return {**result, "fixture_authority": decision,
            "fixture_authority_sha256": _digest(decision),
            "fixture_grant_match": True, "real_actor_authenticated": False,
            "transaction_authority_verified": False}
