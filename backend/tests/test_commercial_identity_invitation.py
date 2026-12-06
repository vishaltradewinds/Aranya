"""Pure invitation policy acceptance; no live identity enrollment."""
from dataclasses import replace
import pytest
from app.commercial_identity_lifecycle import Approval, AuthoritySnapshot
from app.commercial_identity_invitation import Invitation, EnrollmentSnapshot, validate


def fixture():
    invite=Invitation("invite","org","new","a","PRODUCER","a"*64,"authority",200)
    a=AuthoritySnapshot("a","org",True,"ADMIN","COMMERCIAL",True,"authority")
    b=replace(a,actor_id="b")
    enrollment=EnrollmentSnapshot("new","a"*64,True,False,False,False,"org",True,"COMMERCIAL")
    return invite,Approval("b",invite.digest()),a,b,enrollment


def test_initial_registration_is_inactive():
    plan=validate(*fixture(),now=100)
    assert plan["role"]=="PRODUCER" and plan["initial_epoch"]==0
    assert plan["active"] is False
    assert plan["consume_invitation_required"] and plan["separate_activation_required"]
    assert not plan["execution_authorized"] and not plan["credential_issuance_authorized"]


@pytest.mark.parametrize("role",["PRODUCER","FPO","AGGREGATOR","PROCESSOR","BUYER","TRANSPORTER","WAREHOUSE","RESEARCH"])
def test_supported_roles(role):
    i,_,a,b,e=fixture()
    i=replace(i,target_role=role)
    assert validate(i,Approval("b",i.digest()),a,b,e,now=100)["role"]==role


@pytest.mark.parametrize("role",["ADMIN","GOVERNMENT","COMPLIANCE","FOREST_FIELD","UNKNOWN"])
def test_privileged_roles_rejected_even_with_matching_approval(role):
    i,_,a,b,e=fixture()
    i=replace(i,target_role=role)
    with pytest.raises(ValueError):
        validate(i,Approval("b",i.digest()),a,b,e,now=100)


@pytest.mark.parametrize("index,changes",[
    (0,{"expires_at":100}),(0,{"identity_binding":"bad"}),(0,{"target_role":"BUYER"}),
    (1,{"request_digest":"forged"}),(1,{"approver_id":"a"}),(1,{"approver_id":"new"}),
    (2,{"active":False}),(2,{"explicitly_authorized":False}),
    (3,{"organization_id":"foreign"}),(3,{"authority_ref":"other"}),
    (3,{"role":"PRODUCER"}),(3,{"domain":"FOREST"}),
    (4,{"identity_verified":False}),(4,{"identity_exists":True}),
    (4,{"binding_already_registered":True}),(4,{"invitation_consumed":True}),
    (4,{"identity_binding":"b"*64}),(4,{"target_id":"other"}),
    (4,{"organization_id":"other"}),(4,{"organization_active":False}),
    (4,{"organization_domain":"FOREST"}),
])
def test_denied(index,changes):
    args=list(fixture())
    args[index]=replace(args[index],**changes)
    with pytest.raises(ValueError,match="Invitation authority denied"):
        validate(*args,now=100)
