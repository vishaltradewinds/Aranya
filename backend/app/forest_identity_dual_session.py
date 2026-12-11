"""Synthetic dual-session identity review contract, not an authorization executor.

The persisted request/approval, delegations, target and proof must originate from
trusted canonical storage. Bearer credentials authenticate current identities;
they do not themselves prove consent to the request digest. No route or DML.
"""
import time
from .auth import Role
from .forest_identity_lifecycle import plan, require
from .managed_identity_token import ManagedTrust, verify_session


def review(request, approval, initiator, approver, target, proof, *,
           initiator_token, approver_token, trust, resolve_current, synthetic=False):
    require(synthetic is True)
    require(isinstance(trust,ManagedTrust) and trust.domain=="forest")
    # Fail closed through the existing verifier; no unverified claims or legacy fallback.
    first=verify_session(initiator_token,trust,resolve_current)
    second=verify_session(approver_token,trust,resolve_current)
    require(first.user_id!=second.user_id and first.user_id!=request.target_id
            and second.user_id!=request.target_id)
    for actor,expected in ((first,request.initiator_id),(second,approval.approver_id)):
        require(actor.user_id==expected and actor.organization_id==request.organization_id
                and actor.role is Role.FOREST_HEADQUARTERS)
    # Recheck both after the second lookup. The resolver still needs a common
    # transaction and canonical locks before this can mediate actual execution.
    first_again=verify_session(initiator_token,trust,resolve_current)
    second_again=verify_session(approver_token,trust,resolve_current)
    require(first_again==first and second_again==second)
    now=int(time.time())
    require(first.session_expires>now and second.session_expires>now)
    result=plan(request,approval,initiator,approver,target,proof,now=now,synthetic=True)
    return dict(result,dual_current_sessions_reviewed=True,
                initiator_epoch=first.identity_epoch,approver_epoch=second.identity_epoch,
                persisted_approval_authenticated=False,transaction_bound=False,
                production_authorized=False)
