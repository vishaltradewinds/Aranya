"""Cryptographic dual-session reference tests. No actual account bootstrap."""
import time
from dataclasses import replace
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.auth import Role
from app.forest_identity_lifecycle import Action,Request,Approval,Delegation,Target,Proof
from app.managed_identity_token import CurrentIdentity,trust_snapshot,AUDIENCES
from app.forest_identity_dual_session import review

ISSUER="https://forest-fixture.example.test"
HQ=Role.FOREST_HEADQUARTERS
FIELD=Role.FOREST_FIELD
BIND="b"*64

@pytest.fixture
def fixture():
    now=int(time.time())
    key=Ed25519PrivateKey.generate()
    trust=trust_snapshot(ISSUER,"forest",{"fixture":key.public_key().public_bytes_raw().hex()})
    def sign(actor,epoch,**changes):
        claims=dict(sub=actor,org="org",role=HQ.value,domain="forest",epoch=epoch,
                    iat=now,exp=now+120,iss=ISSUER,aud=AUDIENCES["forest"])
        return jwt.encode(claims|changes,key,algorithm="EdDSA",headers={"kid":"fixture"})
    accounts={x:CurrentIdentity(x,"org",HQ,"forest",e,True) for x,e in (("a",3),("b",7))}
    def resolver(u,o,d):return accounts.get(u)
    request=Request("r","org","target",FIELD,"a","da",Action.ENROLL,None,BIND,now-30,now+120)
    authority=Delegation("a","org",HQ,"da",request.action,FIELD,"REQUEST",now-60,now+180,True,True,"FOREST_DEPARTMENT")
    second=replace(authority,actor_id="b",authority_id="db",function="APPROVE")
    approval=Approval("b","db",request.digest(),now-10)
    target=Target("target","org","FOREST_DEPARTMENT",FIELD,False,None,None)
    proof=Proof("target","org",BIND,now-40,now+180,False)
    c=dict(request=request,approval=approval,initiator=authority,approver=second,
           target=target,proof=proof,initiator_token=sign("a",3),approver_token=sign("b",7),
           trust=trust,resolve_current=resolver,synthetic=True)
    return c,accounts,sign

@pytest.mark.parametrize("action,epoch,active,next_epoch",[
    (Action.ENROLL,None,False,0),(Action.REVOKE,0,True,1),(Action.REACTIVATE,1,False,2)])
def test_current_dual_session(fixture,action,epoch,active,next_epoch):
    c,_,_=fixture
    r=replace(c["request"],action=action,expected_epoch=epoch)
    c.update(request=r,approval=replace(c["approval"],request_digest=r.digest()),
             initiator=replace(c["initiator"],action=action),approver=replace(c["approver"],action=action),
             target=replace(c["target"],epoch=epoch,active=active,binding_sha256=None if epoch is None else BIND))
    if action is Action.REVOKE:c["proof"]=None
    result=review(**c)
    assert result["next_epoch"]==next_epoch and result["dual_current_sessions_reviewed"]
    assert (result["initiator_epoch"],result["approver_epoch"])==(3,7)
    assert all(result[k] is False for k in ("persisted_approval_authenticated","transaction_bound","execution_authorized","production_authorized"))

@pytest.mark.parametrize("which,changes",[
    ("a",dict(epoch=4)),("b",dict(epoch=8)),("a",dict(active=False)),("b",dict(active=False)),
    ("a",dict(organization_id="other")),("b",dict(organization_id="other")),
    ("a",dict(role=FIELD)),("b",dict(role=Role.ADMIN)),("b",dict(domain="economy"))])
def test_current_account_change(fixture,which,changes):
    c,accounts,_=fixture
    accounts[which]=replace(accounts[which],**changes)
    with pytest.raises((ValueError,jwt.InvalidTokenError)):review(**c)

@pytest.mark.parametrize("change",["same","swap","expired","wrong_audience","bad_signature","missing","target"])
def test_invalid_session_pair(fixture,change):
    c,accounts,sign=fixture
    if change=="same":c["approver_token"]=c["initiator_token"]
    elif change=="swap":c["initiator_token"],c["approver_token"]=c["approver_token"],c["initiator_token"]
    elif change=="expired":c["approver_token"]=sign("b",7,iat=int(time.time())-60,exp=int(time.time())-1)
    elif change=="wrong_audience":c["approver_token"]=sign("b",7,aud=AUDIENCES["economy"])
    elif change=="bad_signature":c["approver_token"]=jwt.encode({"sub":"b"},"x"*32,algorithm="HS256",headers={"kid":"fixture"})
    elif change=="missing":c["approver_token"]=""
    else:
        accounts["target"]=CurrentIdentity("target","org",HQ,"forest",1,True)
        c["approver_token"]=sign("target",1)
    with pytest.raises((ValueError,jwt.InvalidTokenError)):review(**c)

@pytest.mark.parametrize("part,change",[
    ("approval",dict(request_digest="f"*64)),("initiator",dict(active=False)),
    ("approver",dict(active=False)),("proof",dict(revoked=True)),("target",dict(active=True))])
def test_sessions_do_not_override_policy(fixture,part,change):
    c,_,_=fixture
    c[part]=replace(c[part],**change)
    with pytest.raises(ValueError):review(**c)

def test_revalidate_both_after_lookup(fixture):
    c,accounts,_=fixture
    calls=[]
    def changing(u,o,d):
        calls.append(u)
        if len(calls)==2:accounts["a"]=replace(accounts["a"],epoch=4)
        return accounts.get(u)
    c["resolve_current"]=changing
    with pytest.raises(ValueError):review(**c)
    assert calls==["a","b","a"]

def test_no_production_path(fixture):
    c,_,_=fixture
    for value in (False,1):
        with pytest.raises(ValueError):review(**(c|dict(synthetic=value)))
