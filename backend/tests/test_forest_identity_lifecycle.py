"""Pure policy reference tests: no account, storage, grants or token issuance."""
from dataclasses import replace
import pytest
from app.auth import Role
from app.forest_identity_lifecycle import Action, Request, Delegation, Approval, Target, Proof, plan, MAX_EPOCH

NOW=1000
BIND="a"*64

def case(action=Action.ENROLL):
    epoch=None if action is Action.ENROLL else 4
    r=Request("req","org","field",Role.FOREST_FIELD,"hq1","delegation1",action,epoch,BIND,900,1100)
    a=Approval("hq2","delegation2",r.digest(),950)
    i=Delegation("hq1","org",Role.FOREST_HEADQUARTERS,"delegation1",action,r.target_role,"REQUEST",800,1200,True,True,"FOREST_DEPARTMENT")
    j=replace(i,actor_id="hq2",authority_id="delegation2",function="APPROVE")
    t=Target("field","org","FOREST_DEPARTMENT",r.target_role,action is Action.REVOKE,epoch,None if epoch is None else BIND)
    proof=Proof("field","org",BIND,800,1200,False)
    return dict(request=r,approval=a,initiator=i,approver=j,target=t,proof=proof,now=NOW,synthetic=True)

@pytest.mark.parametrize("action,epoch,active",[(Action.ENROLL,0,True),(Action.REVOKE,5,False),(Action.REACTIVATE,5,True)])
def test_reference_plan(action,epoch,active):
    c=case(action)
    if action is Action.REVOKE:c["proof"]=None
    v=plan(**c)
    assert v["next_epoch"]==epoch and v["active"] is active
    assert v["invalidate_prior_sessions"] is True
    assert v["request_digest"]==c["request"].digest()
    assert all(v[k] is False for k in ("execution_authorized","statutory_authority_verified","grants_changed","token_issued"))

@pytest.mark.parametrize("part,changes",[
    ("initiator",dict(active=False)),("initiator",dict(actor_active=False)),
    ("initiator",dict(role=Role.ADMIN)),("initiator",dict(role=Role.FOREST_FIELD)),
    ("initiator",dict(organization_type="COMMERCIAL")),("initiator",dict(organization_id="other")),
    ("initiator",dict(function="APPROVE")),("initiator",dict(action=Action.REVOKE)),
    ("initiator",dict(target_role=Role.FOREST_IT)),("initiator",dict(valid_until=NOW)),
    ("initiator",dict(valid_from=901)),("approver",dict(actor_active=False)),
    ("approver",dict(valid_from=951)),("approver",dict(authority_id="delegation1")),
    ("approval",dict(approver_id="hq1")),("approval",dict(approver_id="field")),
    ("approval",dict(request_digest="b"*64)),("approval",dict(approved_at=899)),
    ("approval",dict(approved_at=1001)),("target",dict(organization_id="other")),
    ("target",dict(role=Role.FOREST_IT)),("target",dict(organization_type="COMMERCIAL")),
    ("target",dict(active=True)),("target",dict(epoch=0)),("target",dict(binding_sha256=BIND)),
    ("proof",dict(revoked=True)),("proof",dict(valid_until=NOW)),("proof",dict(verified_at=NOW+1)),
    ("proof",dict(binding_sha256="b"*64)),("proof",dict(user_id="other")),
    ("proof",dict(organization_id="other")),("request",dict(expires_at=NOW)),
    ("request",dict(expected_epoch=True)),("request",dict(target_role=Role.ADMIN)),
])
def test_denies(part,changes):
    c=case()
    c[part]=replace(c[part],**changes)
    with pytest.raises(ValueError):plan(**c)

def test_no_simulation_and_no_proof():
    for change in (dict(synthetic=False),dict(synthetic=1),dict(proof=None)):
        with pytest.raises(ValueError):plan(**(case()|change))

def test_stale_epoch_and_wrong_binding():
    for changes in (dict(epoch=3),dict(epoch=True),dict(binding_sha256="b"*64),dict(active=False)):
        c=case(Action.REVOKE);c["target"]=replace(c["target"],**changes)
        with pytest.raises(ValueError):plan(**c)

def test_epoch_exhaustion_and_digest_rebinding():
    c=case(Action.REVOKE)
    c["request"]=replace(c["request"],expected_epoch=MAX_EPOCH)
    c["approval"]=replace(c["approval"],request_digest=c["request"].digest())
    c["target"]=replace(c["target"],epoch=MAX_EPOCH)
    with pytest.raises(ValueError):plan(**c)

def test_long_request_rejected_even_with_matching_approval():
    c=case()
    c["request"]=replace(c["request"],expires_at=1900)
    c["approval"]=replace(c["approval"],request_digest=c["request"].digest())
    with pytest.raises(ValueError):plan(**c)
