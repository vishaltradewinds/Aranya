"""Pure statutory readiness policy; synthetic only, never an authorization service."""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import re


class Phase(str, Enum):
    DRAFT = 'DRAFT'
    APPLICABILITY_REVIEW = 'APPLICABILITY_REVIEW'
    APPROVAL_PENDING = 'APPROVAL_PENDING'
    APPROVED_FOR_DEFINED_WORK = 'APPROVED_FOR_DEFINED_WORK'
    INSTALLATION_ACCEPTED = 'INSTALLATION_ACCEPTED'
    SHADOW_MODE = 'SHADOW_MODE'
    OPERATION_AUTHORIZED = 'OPERATION_AUTHORIZED'
    SUSPENDED = 'SUSPENDED'
    RETIRED = 'RETIRED'


GROUPS = frozenset(f'F{i:02}' for i in range(1, 15))
FLOW = tuple(Phase)[:7]
# Cumulative synthetic acceptance requirements; not a legal applicability list.
GATES = {
    Phase.APPROVAL_PENDING: ('jurisdiction', 'site', 'management_purpose'),
    Phase.APPROVED_FOR_DEFINED_WORK: ('work_authority', 'equipment_qualification', 'sanction_review'),
    Phase.INSTALLATION_ACCEPTED: ('inspection', 'ecological_acceptance', 'asset_mapping'),
    Phase.SHADOW_MODE: ('trial_authority', 'data_controls', 'rollback_plan'),
    Phase.OPERATION_AUTHORIZED: ('independent_shadow_acceptance', 'operation_authority', 'security_acceptance'),
}


@dataclass(frozen=True)
class Scope:
    organization: str
    unit: str
    dossier: str
    digest: str


@dataclass(frozen=True)
class Proof:
    # Construct only from a trusted, independently verified repository snapshot.
    key: str
    scope: Scope
    evidence: str
    issuer: str
    verifier: str
    valid_from: datetime
    valid_until: datetime
    verified: bool = False
    revoked: bool = False


@dataclass(frozen=True)
class Assessment:
    group: str
    disposition: str
    reason: str
    proof: Proof
    requirements: tuple[str, ...] = ()


@dataclass(frozen=True)
class Snapshot:
    scope: Scope
    submitter: str
    phase: Phase
    assessments: tuple[Assessment, ...] = ()
    proofs: tuple[Proof, ...] = ()
    simulation: bool = True


@dataclass(frozen=True)
class Result:
    eligible_for_simulation: bool
    reasons: tuple[str, ...]
    physical_activation_authorized: bool = False


def _aware(value):
    return isinstance(value, datetime) and value.utcoffset() is not None


def _valid(proof, scope, submitter, now):
    return (proof.scope == scope and proof.verified is True and proof.revoked is False
            and all(isinstance(x, str) and x.strip() for x in
                    (proof.key, proof.evidence, proof.issuer, proof.verifier))
            and proof.verifier not in (submitter, proof.issuer)
            and _aware(proof.valid_from) and _aware(proof.valid_until)
            and proof.valid_from <= now < proof.valid_until)


def evaluate(snapshot: Snapshot, target: Phase, actor: str, now: datetime) -> Result:
    """Evaluate a trusted synthetic snapshot, never accept raw request data here.

    Persistence, authority verification, transactional locks and emergency reporting
    belong to separate layers. No state is changed and no physical action is enabled.
    """
    reasons = set()
    s = snapshot.scope
    if snapshot.simulation is not True:
        return Result(False, ('LIVE_DISABLED',))
    if (not _aware(now) or not all(isinstance(x, str) and x.strip() for x in
                                  (s.organization, s.unit, s.dossier, snapshot.submitter, actor))
            or not isinstance(s.digest, str) or not re.fullmatch(r'[0-9a-f]{64}', s.digest)):
        return Result(False, ('INVALID_CONTEXT',))
    if not isinstance(snapshot.phase, Phase) or not isinstance(target, Phase):
        return Result(False, ('INVALID_PHASE',))
    if snapshot.phase not in FLOW or target not in FLOW or FLOW.index(target) != FLOW.index(snapshot.phase) + 1:
        return Result(False, ('TRANSITION_NOT_ALLOWED',))
    if actor == snapshot.submitter:
        reasons.add('SELF_APPROVAL')
    proofs = {}
    for p in snapshot.proofs:
        if p.key in proofs:
            reasons.add('DUPLICATE_PROOF:' + p.key)
        proofs[p.key] = p
    def require(key, *, actor_bound=False):
        p = proofs.get(key)
        if not p or not _valid(p, s, snapshot.submitter, now) or (actor_bound and p.issuer != actor):
            reasons.add('MISSING_OR_INVALID:' + key)
    # A phase-specific authority proof must explicitly name the acting human.
    require('action:' + target.value, actor_bound=True)
    if FLOW.index(target) >= FLOW.index(Phase.APPROVAL_PENDING):
        seen = set()
        for a in snapshot.assessments:
            if a.group not in GROUPS or a.group in seen:
                reasons.add('INVALID_ASSESSMENT_GROUP:' + a.group)
            seen.add(a.group)
            if (not a.reason.strip() or a.proof.key != 'assessment:' + a.group
                    or not _valid(a.proof, s, snapshot.submitter, now)):
                reasons.add('INVALID_ASSESSMENT:' + a.group)
            if a.disposition == 'NOT_APPLICABLE' and not a.requirements:
                continue
            if (a.disposition != 'APPLICABLE' or not a.requirements
                    or len(set(a.requirements)) != len(a.requirements)
                    or any(not re.fullmatch(r'[A-Za-z0-9_-]+', k) for k in a.requirements)):
                reasons.add('UNRESOLVED_APPLICABILITY:' + a.group)
                continue
            if FLOW.index(target) >= FLOW.index(Phase.APPROVED_FOR_DEFINED_WORK):
                for requirement in a.requirements:
                    require('permit:' + a.group + ':' + requirement)
        for group in GROUPS - seen:
            reasons.add('UNASSESSED:' + group)
    for phase, keys in GATES.items():
        if FLOW.index(target) >= FLOW.index(phase):
            for key in keys:
                require(key)
    return Result(not reasons, tuple(sorted(reasons)))
