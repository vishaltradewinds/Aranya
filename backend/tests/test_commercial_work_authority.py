"""Fresh synthetic workflow scope and transaction denial tests."""
from datetime import datetime, timezone
import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("ARANYA_JWT_SECRET","synthetic-work-test-key-0123456789")
from app import db, main, journey_api, work_api, transaction_api, network_api
from app.auth import Principal, Role, issue_token

def auth(user="owner",org="a",role=Role.PRODUCER):
    return {"Authorization":"Bearer "+issue_token(Principal(user,org,role))}

@pytest.fixture
def api(monkeypatch):
    engine=create_engine("sqlite://",poolclass=StaticPool,connect_args={"check_same_thread":False})
    db.Base.metadata.create_all(engine)
    sessions=sessionmaker(bind=engine,expire_on_commit=False)
    now=datetime.now(timezone.utc)
    with sessions() as s:
        for org in ("a","b"):
            s.add(db.OrganizationRecord(id=org,name=org,org_type="COMMERCIAL",created_at=now))
        s.flush()
        for user,org,role,active in [("owner","a","PRODUCER",True),("receiver","a","PRODUCER",True),
            ("peer","a","PRODUCER",True),("foreign","b","PRODUCER",True),("admin","b","ADMIN",True),
            ("inactive","a","PRODUCER",False),("reviewer","b","COMPLIANCE",True),("same-reviewer","a","COMPLIANCE",True)]:
            s.add(db.UserRecord(id=user,organization_id=org,name=user,role=role,active=active,created_at=now))
        s.commit()
    monkeypatch.setattr(db,"engine",engine)
    for module in (journey_api,work_api,transaction_api,network_api):
        monkeypatch.setattr(module,"SessionLocal",sessions)
    yield TestClient(main.app),sessions,engine
    engine.dispose()

def make_journey(c):
    res=c.post("/api/v1/journeys",headers=auth(),json={"message":"I have 2 kg bamboo"})
    assert res.status_code==201,res.text
    return res.json()["id"]

def confirm(c,j):
    res=c.post("/api/v1/journeys/"+j+"/advance",headers=auth(),
        json={"state":"INTENT_CONFIRMED","next_action":"untrusted"})
    assert res.status_code==200,res.text
    assert res.json()["next_action"]=="plan_work"

def make_task(c,j,**extra):
    res=c.post("/api/v1/work/tasks",headers=auth(),
        json={"journey_id":j,"task_type":"SERVICE","title":"Synthetic work",**extra})
    assert res.status_code==201,res.text
    return res.json()["id"]

def progress(c,t):
    for state in ("ACCEPTED","IN_PROGRESS"):
        assert c.post("/api/v1/work/tasks/"+t+"/state",headers=auth(),json={"state":state}).status_code==200

def test_scope_and_state(api):
    c,sessions,_=api
    j=make_journey(c)
    with sessions() as s:
        binding=s.get(db.CommercialJourneyScope,j)
        assert (binding.owner_id,binding.organization_id)==("owner","a")
        now=datetime.now(timezone.utc)
        s.add(db.JourneyRecord(id="legacy",stakeholder_id="owner",intent_type="I_HAVE",
            journey_key="resource_to_outcome",state="INTENT_IDENTIFIED",intent_payload={},
            next_action="intent_confirm",created_at=now,updated_at=now))
        s.commit()
    assert c.get("/api/v1/journeys/legacy",headers=auth()).status_code==404
    assert c.get("/api/v1/journeys/"+j,headers=auth()).status_code==200
    for h in (auth("peer"),auth("foreign","b"),auth("admin","b",Role.ADMIN)):
        assert c.get("/api/v1/journeys/"+j,headers=h).status_code==404
        assert c.post("/api/v1/journeys/"+j+"/advance",headers=h,
            json={"state":"INTENT_CONFIRMED","next_action":"x"}).status_code==404
    assert c.post("/api/v1/work/tasks",headers=auth(),json={"journey_id":j,
        "task_type":"SERVICE","title":"Synthetic work"}).status_code==409
    assert c.post("/api/v1/journeys/"+j+"/advance",headers=auth(),
        json={"state":"COMPLETED","next_action":"x"}).status_code==409
    confirm(c,j)
    foreign=c.post("/api/v1/networks",headers=auth("foreign","b"),
        json={"name":"Foreign network","network_type":"FPO"}).json()["id"]
    assert c.post("/api/v1/work/tasks",headers=auth(),json={"journey_id":j,
        "network_id":foreign,"task_type":"SERVICE","title":"Synthetic work"}).status_code==404
    t=make_task(c,j)
    for h in (auth("peer"),auth("foreign","b"),auth("admin","b",Role.ADMIN)):
        assert c.get("/api/v1/work/tasks/"+t,headers=h).status_code==404
        assert c.post("/api/v1/work/tasks/"+t+"/state",headers=h,json={"state":"ACCEPTED"}).status_code==404
    assert c.post("/api/v1/work/tasks/"+t+"/state",headers=auth(),json={"state":"COMPLETED"}).status_code==409
    progress(c,t)
    outcome="/api/v1/work/tasks/"+t+"/outcomes"
    assert c.post(outcome,headers=auth(),json={"outcome_type":"SERVICE","evidence_id":"forged"}).status_code==409
    res=c.post(outcome,headers=auth(),json={"outcome_type":"SERVICE"})
    assert res.status_code==201,res.text
    assert res.json()["state"]=="CLAIMED"
    assert c.get("/api/v1/work/tasks/"+t,headers=auth()).json()["state"]=="EVIDENCE_PENDING"
    assert c.post(outcome,headers=auth(),json={"outcome_type":"SERVICE"}).status_code==409

def test_handover_and_settlement_hold(api):
    c,sessions,engine=api
    j=make_journey(c);confirm(c,j);t=make_task(c,j);progress(c,t)
    path="/api/v1/transactions/tasks/"+t+"/handover"
    for user,code in [("owner",409),("foreign",404),("inactive",404),("unknown",404)]:
        assert c.post(path,headers=auth(),json={"to_party":user}).status_code==code
    assert c.post(path,headers=auth(),json={"to_party":"receiver","evidence_id":"forged"}).status_code==409
    result=c.post(path,headers=auth(),json={"to_party":"receiver"})
    assert result.status_code==201,result.text
    hid=result.json()["id"]
    with sessions() as s:
        binding=s.get(db.CommercialHandoverScope,hid)
        assert (binding.task_id,binding.journey_id,binding.sender_id,binding.recipient_id)==(t,j,"owner","receiver")
    assert c.post(path,headers=auth(),json={"to_party":"peer"}).status_code==409
    accept="/api/v1/transactions/handovers/"+hid+"/accept"
    for h in (auth(),auth("peer"),auth("foreign","b"),auth("admin","b",Role.ADMIN)):
        assert c.post(accept,headers=h,json={}).status_code==404
    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET active=false WHERE id='owner'"))
    assert c.post(accept,headers=auth("receiver"),json={}).status_code==404
    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET active=true WHERE id='owner'"))
    assert c.post(accept,headers=auth("receiver"),json={}).status_code==200
    assert c.post(accept,headers=auth("receiver"),json={}).status_code==409
    assert c.get("/api/v1/work/tasks/"+t,headers=auth()).json()["state"]=="EVIDENCE_PENDING"
    proposal="/api/v1/transactions/tasks/"+t+"/settlements"
    data={"payer":"receiver","payee":"owner","amount":100,"basis":"fixture"}
    assert c.post(proposal,headers=auth(),json=data).status_code==409
    assert c.post(proposal,headers=auth("receiver"),json=data).status_code==404
    assert c.post("/api/v1/transactions/settlements/legacy/accept",headers=auth()).status_code==404
    with sessions() as s:
        assert s.query(db.SettlementRecord).count()==0

def test_evidence_required_work_is_held(api):
    c,_,_=api
    j=make_journey(c);confirm(c,j);t=make_task(c,j,evidence_required=["PHOTO"]);progress(c,t)
    assert c.post("/api/v1/work/tasks/"+t+"/outcomes",headers=auth(),json={"outcome_type":"SERVICE"}).status_code==409
    assert c.post("/api/v1/transactions/tasks/"+t+"/handover",headers=auth(),json={"to_party":"receiver"}).status_code==409


def capture(c,t,kind="PHOTO",payload=b"synthetic task evidence",headers=None):
    return c.post("/api/v1/work/tasks/"+t+"/evidence",headers=headers or auth(),
        params={"evidence_type":kind},files={"file":("fixture.bin",payload,"application/octet-stream")})

def test_transactional_task_evidence_and_review(api):
    import hashlib
    c,sessions,engine=api
    j=make_journey(c);confirm(c,j)
    t=make_task(c,j,evidence_required=["PHOTO"]);progress(c,t)
    another=make_task(c,j);progress(c,another)
    assert capture(c,t,headers=auth("foreign","b")).status_code==404
    assert capture(c,t,payload=b"").status_code==422
    assert capture(c,t,kind="UNKNOWN").status_code==422
    assert capture(c,t,payload=b"x"*1048577).status_code==413
    foreign=capture(c,another)
    assert foreign.status_code==201,foreign.text
    wrong=capture(c,t,kind="NOTE")
    assert wrong.status_code==201,wrong.text
    data=b"synthetic task evidence"
    res=capture(c,t,payload=data)
    assert res.status_code==201,res.text
    eid=res.json()["id"]
    assert res.json()["content_hash"]==hashlib.sha256(data).hexdigest()
    assert res.json()["storage_status"]=="DB_STORED"
    with sessions() as s:
        binding=s.get(db.CommercialTaskEvidence,eid)
        obj=s.get(db.EvidenceObjectRecord,eid)
        assert binding.payload==data and obj.entity_id==t and obj.content_hash==binding.content_hash
    download="/api/v1/work/tasks/"+t+"/evidence/"+eid
    downloaded=c.get(download,headers=auth())
    assert downloaded.status_code==200 and downloaded.content==data
    assert downloaded.headers["cache-control"]=="no-store"
    assert c.get(download,headers=auth("peer")).status_code==404
    assert c.get(download,headers=auth("admin","b",Role.ADMIN)).status_code==404
    path="/api/v1/work/tasks/"+t+"/outcomes"
    for invalid in (foreign.json()["id"],wrong.json()["id"],"forged"):
        assert c.post(path,headers=auth(),json={"outcome_type":"SERVICE","evidence_id":invalid}).status_code==409
    result=c.post(path,headers=auth(),json={"outcome_type":"SERVICE","evidence_id":eid})
    assert result.status_code==201,result.text
    oid=result.json()["id"]
    review=path+"/"+oid+"/review"
    reviewer=auth("reviewer","b",Role.COMPLIANCE)
    assert c.get(review,headers=reviewer).status_code==404
    assert c.get(download,headers=reviewer).status_code==404
    with sessions() as s:
        for actor,org in (("reviewer","b"),("same-reviewer","a")):
            s.add(db.CommercialTaskReviewGrant(task_id=t,reviewer_id=actor,reviewer_org_id=org,
                active=True,authority_ref="synthetic documentary review"))
        s.commit()
    assert c.get(review,headers=auth("same-reviewer","a",Role.COMPLIANCE)).status_code==404
    assert c.get(download,headers=reviewer).content==data
    inspected=c.get(review,headers=reviewer)
    assert inspected.status_code==200,inspected.text
    digest=inspected.json()["expected_digest"]
    assert c.post(review,headers=reviewer,json={"note":"fixture","expected_digest":"0"*64}).status_code==409
    answer=c.post(review,headers=reviewer,json={"note":"document checked","expected_digest":digest})
    assert answer.status_code==201,answer.text
    assert answer.json()=={"outcome_id":oid,"state":"DOCUMENTED","outcome_digest":digest,
        "physical_outcome_verified":False,"payable":False}
    assert c.post(review,headers=reviewer,json={"note":"fixture","expected_digest":digest}).status_code==409
    assert c.get("/api/v1/work/tasks/"+t,headers=auth()).json()["state"]=="EVIDENCE_PENDING"
    with sessions() as s:
        receipt=s.get(db.CommercialOutcomeReview,oid)
        assert receipt.content_hash==hashlib.sha256(data).hexdigest()
        assert receipt.outcome_digest==digest
        s.get(db.CommercialTaskReviewGrant,(t,"reviewer")).active=False
        s.commit()
    assert c.get(download,headers=reviewer).status_code==404
    assert c.get(review,headers=reviewer).status_code==404
    assert c.post("/api/v1/transactions/tasks/"+t+"/settlements",headers=auth(),
        json={"payer":"receiver","payee":"owner","amount":100,"basis":"fixture","outcome_id":oid}).status_code==409

def test_multi_type_requirement_and_exact_handover(api):
    c,_,_=api
    j=make_journey(c);confirm(c,j)
    t=make_task(c,j,evidence_required=["PHOTO","DOCUMENT"]);progress(c,t)
    res=capture(c,t)
    assert res.status_code==201,res.text
    eid=res.json()["id"]
    assert c.post("/api/v1/work/tasks/"+t+"/outcomes",headers=auth(),json={
        "outcome_type":"SERVICE","evidence_id":eid}).status_code==409
    assert c.post("/api/v1/transactions/tasks/"+t+"/handover",headers=auth(),json={
        "to_party":"receiver","evidence_id":eid}).status_code==409
    t2=make_task(c,j,evidence_required=["PHOTO"]);progress(c,t2)
    bound=capture(c,t2)
    assert bound.status_code==201,bound.text
    path="/api/v1/transactions/tasks/"+t2+"/handover"
    assert c.post(path,headers=auth(),json={"to_party":"receiver","evidence_id":eid}).status_code==409
    assert c.post(path,headers=auth(),json={"to_party":"receiver","evidence_id":bound.json()["id"]}).status_code==201


def test_multi_object_manifest_and_exact_documentary_review(api):
    from app.commercial_task_evidence import canonical_digest
    c,sessions,_=api
    j=make_journey(c);confirm(c,j)
    t=make_task(c,j,evidence_required=["PHOTO","DOCUMENT"]);progress(c,t)
    t2=make_task(c,j);progress(c,t2)
    photo=capture(c,t,"PHOTO",b"photo fixture").json()["id"]
    document=capture(c,t,"DOCUMENT",b"document fixture").json()["id"]
    other=capture(c,t2,"DOCUMENT",b"foreign task").json()["id"]
    path="/api/v1/work/tasks/"+t+"/outcomes"
    for ids in ([photo],[photo,photo],[photo,other],[]):
        assert c.post(path,headers=auth(),json={"outcome_type":"SERVICE","evidence_ids":ids}).status_code==409
    assert c.post(path,headers=auth(),json={"outcome_type":"SERVICE","evidence_ids":[photo,document],"evidence_id":photo}).status_code==422
    result=c.post(path,headers=auth(),json={"outcome_type":"SERVICE","evidence_ids":[document,photo]})
    assert result.status_code==201,result.text
    oid=result.json()["id"]
    with sessions() as s:
        manifest=s.get(db.CommercialOutcomeManifest,oid)
        assert manifest.manifest["version"]==2
        assert manifest.manifest["required_types"]==["DOCUMENT","PHOTO"]
        assert [item["id"] for item in manifest.manifest["items"]]==sorted([photo,document])
        assert canonical_digest(manifest.manifest)==manifest.manifest_digest==result.json()["manifest_digest"]
        s.add(db.CommercialTaskReviewGrant(task_id=t,reviewer_id="reviewer",reviewer_org_id="b",
            active=True,authority_ref="synthetic independent review"))
        s.commit()
    reviewer=auth("reviewer","b",Role.COMPLIANCE)
    review=path+"/"+oid+"/review"
    inspection=c.get(review,headers=reviewer)
    assert inspection.status_code==200,inspection.text
    packet=inspection.json()
    assert len(packet["manifest"]["items"])==2
    # A changed registry record must invalidate the entire manifest, even when
    # it is not the first (legacy anchor) evidence item.
    other_id=sorted([photo,document])[1]
    with sessions() as s:
        obj=s.get(db.EvidenceObjectRecord,other_id)
        original_hash=obj.content_hash
        obj.content_hash="0"*64
        s.commit()
    assert c.post(review,headers=reviewer,json={"note":"fixture","expected_digest":packet["expected_digest"]}).status_code==409
    with sessions() as s:
        s.get(db.EvidenceObjectRecord,other_id).content_hash=original_hash
        s.commit()
    result=c.post(review,headers=reviewer,json={"note":"both items checked","expected_digest":packet["expected_digest"]})
    assert result.status_code==201,result.text
    assert result.json()["physical_outcome_verified"] is False and result.json()["payable"] is False
    with sessions() as s:
        assert s.get(db.CommercialOutcomeReview,oid).outcome_digest==packet["expected_digest"]
    assert c.post(review,headers=reviewer,json={"note":"replay","expected_digest":packet["expected_digest"]}).status_code==409


def test_multi_evidence_handover_acknowledgement(api):
    from app.commercial_task_evidence import canonical_digest
    c,sessions,_=api
    j=make_journey(c);confirm(c,j)
    t=make_task(c,j,evidence_required=["PHOTO","DOCUMENT"]);progress(c,t)
    photo=capture(c,t,"PHOTO",b"photo").json()["id"]
    doc=capture(c,t,"DOCUMENT",b"document").json()["id"]
    unused=capture(c,t,"NOTE",b"not shared").json()["id"]
    path="/api/v1/transactions/tasks/"+t+"/handover"
    for ids in ([photo],[photo,photo],[]):
        assert c.post(path,headers=auth(),json={"to_party":"receiver","evidence_ids":ids}).status_code==409
    result=c.post(path,headers=auth(),json={"to_party":"receiver","evidence_ids":[doc,photo],"notes":"original terms","quantity":2,"unit":"kg"})
    assert result.status_code==201,result.text
    hid=result.json()["id"]
    packet="/api/v1/transactions/handovers/"+hid+"/packet"
    accept="/api/v1/transactions/handovers/"+hid+"/accept"
    receiver=auth("receiver")
    for h in (auth(),auth("peer"),auth("foreign","b"),auth("admin","b",Role.ADMIN)):
        assert c.get(packet,headers=h).status_code==404
    inspected=c.get(packet,headers=receiver)
    assert inspected.status_code==200,inspected.text
    body=inspected.json()
    digest=body["packet_digest"]
    assert digest==canonical_digest(body["packet"])==result.json()["packet_digest"]
    assert body["packet"]["notes"]=="original terms"
    assert [i["id"] for i in body["packet"]["evidence"]["items"]]==sorted([photo,doc])
    assert c.get(packet+"/evidence/"+doc,headers=receiver).content==b"document"
    assert c.get(packet+"/evidence/"+unused,headers=receiver).status_code==404
    assert c.post(accept,headers=receiver,json={}).status_code==409
    assert c.post(accept,headers=receiver,json={"expected_digest":"0"*64}).status_code==409
    with sessions() as s:
        obj=s.get(db.EvidenceObjectRecord,doc);original=obj.content_hash
        obj.content_hash="0"*64;s.commit()
    assert c.post(accept,headers=receiver,json={"expected_digest":digest}).status_code==409
    with sessions() as s:
        s.get(db.EvidenceObjectRecord,doc).content_hash=original
        s.get(db.HandoverRecord,hid).quantity=3;s.commit()
    assert c.post(accept,headers=receiver,json={"expected_digest":digest}).status_code==409
    with sessions() as s:
        s.get(db.HandoverRecord,hid).quantity=2;s.commit()
    assert c.post(accept,headers=receiver,json={"expected_digest":digest,"notes":"received"}).status_code==200
    assert c.post(accept,headers=receiver,json={"expected_digest":digest}).status_code==409
    with sessions() as s:
        receipt=s.get(db.CommercialHandoverAcknowledgement,hid)
        assert receipt.packet_digest==digest and receipt.recipient_id=="receiver" and receipt.note=="received"
        assert s.get(db.HandoverRecord,hid).notes=="original terms"
    assert c.get("/api/v1/work/tasks/"+t,headers=auth()).json()["state"]=="EVIDENCE_PENDING"


def test_review_receipt_recovery_is_actor_bound(api):
    c,sessions,_=api
    j=make_journey(c);confirm(c,j)
    t=make_task(c,j,evidence_required=["DOCUMENT"]);progress(c,t)
    eid=capture(c,t,"DOCUMENT",b"document").json()["id"]
    base="/api/v1/work/tasks/"+t+"/outcomes"
    claim=c.post(base,headers=auth(),json={"outcome_type":"SERVICE","evidence_id":eid})
    assert claim.status_code==201,claim.text
    oid=claim.json()["id"]
    review=base+"/"+oid+"/review"
    receipt=review+"/receipt"
    reviewer=auth("reviewer","b",Role.COMPLIANCE)
    with sessions() as s:
        s.add(db.CommercialTaskReviewGrant(task_id=t,reviewer_id="reviewer",reviewer_org_id="b",
            active=True,authority_ref="synthetic review"))
        s.commit()
    assert c.get(receipt,headers=reviewer).status_code==404
    digest=c.get(review,headers=reviewer).json()["expected_digest"]
    assert c.post(review,headers=reviewer,json={"note":"checked","expected_digest":digest}).status_code==201
    recovered=c.get(receipt,headers=reviewer)
    assert recovered.status_code==200,recovered.text
    body=recovered.json()
    assert recovered.headers["cache-control"]=="no-store"
    assert body["receipt_state"]=="RECORDED" and body["outcome_digest"]==digest
    assert body["manifest_version"]==2 and body["note"]=="checked"
    assert not any(body[k] for k in ("current_evidence_verified","historical_authority_verified","physical_outcome_verified","payable"))
    assert c.get(receipt,headers=auth("same-reviewer","a",Role.COMPLIANCE)).status_code==404
    assert c.get(receipt.replace(oid,"missing"),headers=reviewer).status_code==404
    assert c.post(review,headers=reviewer,json={"note":"replay","expected_digest":digest}).status_code==409
    with sessions() as s:
        s.get(db.EvidenceObjectRecord,eid).content_hash="0"*64;s.commit()
    # Historic receipt recovery is not current evidence verification.
    assert c.get(receipt,headers=reviewer).json()==body
    with sessions() as s:
        s.get(db.WorkOutcomeRecord,oid).notes="changed";s.commit()
    assert c.get(receipt,headers=reviewer).status_code==409
    with sessions() as s:
        s.get(db.CommercialTaskReviewGrant,(t,"reviewer")).active=False;s.commit()
    assert c.get(receipt,headers=reviewer).status_code==404

def test_handover_receipt_recovery_after_sender_revocation(api):
    c,sessions,_=api
    j=make_journey(c);confirm(c,j)
    t=make_task(c,j,evidence_required=["PHOTO"]);progress(c,t)
    eid=capture(c,t).json()["id"]
    h=c.post("/api/v1/transactions/tasks/"+t+"/handover",headers=auth(),
             json={"to_party":"receiver","evidence_id":eid,"notes":"original terms"})
    assert h.status_code==201,h.text
    hid=h.json()["id"];digest=h.json()["packet_digest"]
    base="/api/v1/transactions/handovers/"+hid
    receiver=auth("receiver")
    assert c.get(base+"/receipt",headers=receiver).status_code==404
    assert c.post(base+"/accept",headers=receiver,json={"notes":"received","expected_digest":digest}).status_code==200
    recovered=c.get(base+"/receipt",headers=receiver)
    assert recovered.status_code==200,recovered.text
    body=recovered.json()
    assert recovered.headers["cache-control"]=="no-store"
    assert body["receipt_state"]=="RECORDED" and body["packet_digest"]==digest and body["note"]=="received"
    assert not body["payable"] and not body["current_evidence_verified"]
    for actor in (auth(),auth("peer"),auth("foreign","b"),auth("admin","b",Role.ADMIN)):
        assert c.get(base+"/receipt",headers=actor).status_code==404
    assert c.post(base+"/accept",headers=receiver,json={"expected_digest":digest}).status_code==409
    with sessions() as s:
        s.get(db.UserRecord,"owner").active=False
        s.get(db.EvidenceObjectRecord,eid).content_hash="0"*64
        s.commit()
    assert c.get(base+"/receipt",headers=receiver).json()==body
    with sessions() as s:
        s.get(db.UserRecord,"receiver").active=False;s.commit()
    assert c.get(base+"/receipt",headers=receiver).status_code==403


def test_owner_discovery_pages_and_scope(api):
    c,sessions,engine=api
    j=make_journey(c);confirm(c,j)
    j2=make_journey(c)
    t=make_task(c,j);t2=make_task(c,j)
    other=c.post("/api/v1/journeys",headers=auth("peer"),json={"message":"I have honey"}).json()["id"]
    with sessions() as s:
        now=datetime.now(timezone.utc)
        s.add(db.JourneyRecord(id="legacy",stakeholder_id="owner",intent_type="I_HAVE",journey_key="legacy",
            state="INTENT_IDENTIFIED",intent_payload={},next_action="intent_confirm",created_at=now,updated_at=now))
        s.commit()
    for path,ids in (("/api/v1/journeys",[j,j2]),("/api/v1/work/tasks?journey_id="+j,[t,t2])):
        sep="&" if "?" in path else "?"
        first=c.get(path+sep+"limit=1",headers=auth())
        assert first.status_code==200 and first.headers["cache-control"]=="no-store"
        page=first.json()
        assert [x["id"] for x in page["items"]]==sorted(ids)[:1]
        second=c.get(path+sep+"limit=1&after="+page["next_cursor"],headers=auth()).json()
        assert [x["id"] for x in second["items"]]==sorted(ids)[1:] and second["next_cursor"] is None
        assert c.get(path+sep+"limit=51",headers=auth()).status_code==422
    assert [x["id"] for x in c.get("/api/v1/journeys",headers=auth("peer")).json()["items"]]==[other]
    for h in (auth("peer"),auth("foreign","b"),auth("admin","b",Role.ADMIN)):
        assert c.get("/api/v1/work/tasks?journey_id="+j,headers=h).status_code==404
    with engine.begin() as conn:conn.execute(text("UPDATE users SET active=false WHERE id='owner'"))
    assert c.get("/api/v1/journeys",headers=auth()).status_code==403

def test_task_recovery_after_committed_writes(api):
    c,_,engine=api
    j=make_journey(c);confirm(c,j);t=make_task(c,j,evidence_required=["PHOTO"]);progress(c,t)
    eid=capture(c,t).json()["id"]
    claim=c.post("/api/v1/work/tasks/"+t+"/outcomes",headers=auth(),
        json={"outcome_type":"SERVICE","evidence_ids":[eid]}).json()
    proposal=c.post("/api/v1/transactions/tasks/"+t+"/handover",headers=auth(),
        json={"to_party":"receiver","evidence_ids":[eid],"quantity":2,"unit":"kg"}).json()
    path="/api/v1/work/tasks/"+t+"/recovery"
    r=c.get(path,headers=auth());assert r.status_code==200,r.text
    data=r.json()
    assert r.headers["cache-control"]=="no-store" and data["state"]=="HANDOVER_PENDING"
    assert data["outcome"]["id"]==claim["id"] and data["outcome"]["manifest_digest"]==claim["manifest_digest"]
    assert data["handover"]["id"]==proposal["id"] and data["handover"]["packet_digest"]==proposal["packet_digest"]
    assert data["evidence"][0]["id"]==eid and "payload" not in data["evidence"][0]
    assert not data["physical_outcome_verified"] and not data["payable"]
    for h in (auth("receiver"),auth("peer"),auth("foreign","b"),auth("admin","b",Role.ADMIN),auth("reviewer","b",Role.COMPLIANCE)):
        assert c.get(path,headers=h).status_code==404
    with engine.begin() as conn:
        conn.execute(text("UPDATE evidence_objects SET content_hash=:d WHERE id=:e"),{"d":"0"*64,"e":eid})
    assert c.get(path,headers=auth()).status_code==409

def test_discovery_fails_closed_in_managed_runtime(api,monkeypatch):
    from types import SimpleNamespace
    c,_,_=api
    j=make_journey(c);confirm(c,j);t=make_task(c,j)
    for module in (journey_api,work_api):monkeypatch.setattr(module,"RUNTIME",SimpleNamespace(managed=True))
    for path in ("/api/v1/journeys","/api/v1/work/tasks?journey_id="+j,"/api/v1/work/tasks/"+t+"/recovery"):
        assert c.get(path,headers=auth()).status_code==503


def test_reviewer_assignment_discovery(api):
    c,sessions,engine=api
    j=make_journey(c);confirm(c,j)
    ids=[]
    for _ in range(2):
        t=make_task(c,j,evidence_required=["PHOTO"]);progress(c,t)
        e=capture(c,t).json()["id"]
        o=c.post("/api/v1/work/tasks/"+t+"/outcomes",headers=auth(),
            json={"outcome_type":"SERVICE","evidence_ids":[e]}).json()["id"]
        ids.append((t,o))
    path="/api/v1/work/review-assignments"
    reviewer=auth("reviewer","b",Role.COMPLIANCE)
    same=auth("same-reviewer","a",Role.COMPLIANCE)
    assert c.get(path,headers=reviewer).json()["items"]==[]
    assert c.get(path,headers=auth("admin","b",Role.ADMIN)).status_code==403
    with sessions() as s:
        for t,o in ids:
            for user,org in (("reviewer","b"),("same-reviewer","a")):
                s.add(db.CommercialTaskReviewGrant(task_id=t,reviewer_id=user,reviewer_org_id=org,active=True,authority_ref="synthetic assignment"))
        s.commit()
    assert c.get(path,headers=same).json()["items"]==[]
    first=c.get(path+"?limit=1",headers=reviewer)
    assert first.status_code==200 and first.headers["cache-control"]=="no-store"
    data=first.json()
    assert data["items"][0]["outcome_id"]==sorted(o for t,o in ids)[0]
    assert c.get(path+"?limit=1&after="+data["next_cursor"],headers=reviewer).json()["items"][0]["outcome_id"]==sorted(o for t,o in ids)[1]
    t,o=ids[0]
    review="/api/v1/work/tasks/"+t+"/outcomes/"+o+"/review"
    packet=c.get(review,headers=reviewer).json()
    assert c.post(review,headers=reviewer,json={"expected_digest":packet["expected_digest"],"note":"synthetic review"}).status_code==201
    assert {row["outcome_id"]:row["state"] for row in c.get(path,headers=reviewer).json()["items"]}[o]=="DOCUMENTED"
    with engine.begin() as conn:
        conn.execute(text("UPDATE commercial_task_review_grants SET active=false WHERE task_id=:t AND reviewer_id='reviewer'"),{"t":t})
    assert [row["outcome_id"] for row in c.get(path,headers=reviewer).json()["items"]]==[ids[1][1]]

def test_incoming_handover_discovery(api):
    c,_,engine=api
    j=make_journey(c);confirm(c,j)
    ids=[]
    for _ in range(2):
        t=make_task(c,j,evidence_required=["PHOTO"]);progress(c,t)
        e=capture(c,t).json()["id"]
        h=c.post("/api/v1/transactions/tasks/"+t+"/handover",headers=auth(),
            json={"to_party":"receiver","evidence_ids":[e]}).json()
        ids.append(h)
    path="/api/v1/transactions/handovers"
    receiver=auth("receiver")
    for a in (auth(),auth("peer"),auth("foreign","b"),auth("admin","b",Role.ADMIN)):
        assert c.get(path,headers=a).json()["items"]==[]
    first=c.get(path+"?limit=1",headers=receiver)
    assert first.status_code==200 and first.headers["cache-control"]=="no-store"
    data=first.json()
    assert data["items"][0]["handover_id"]==sorted(h["id"] for h in ids)[0]
    assert c.get(path+"?limit=1&after="+data["next_cursor"],headers=receiver).json()["items"][0]["handover_id"]==sorted(h["id"] for h in ids)[1]
    h=ids[0]
    assert c.post(path+"/"+h["id"]+"/accept",headers=receiver,json={"expected_digest":h["packet_digest"]}).status_code==200
    with engine.begin() as conn:conn.execute(text("UPDATE users SET active=false WHERE id='owner'"))
    assert c.get(path,headers=receiver).json()["items"]==[{"handover_id":h["id"],"task_id":h["task_id"],"state":"ACCEPTED","sender_id":"owner"}]
    assert c.get(path+"/"+h["id"]+"/receipt",headers=receiver).status_code==200
    with engine.begin() as conn:conn.execute(text("UPDATE users SET active=false WHERE id='receiver'"))
    assert c.get(path,headers=receiver).status_code==403

def test_assignment_discovery_managed_hold(api,monkeypatch):
    from types import SimpleNamespace
    c,_,_=api
    monkeypatch.setattr(work_api,"RUNTIME",SimpleNamespace(managed=True))
    monkeypatch.setattr(transaction_api,"RUNTIME",SimpleNamespace(managed=True))
    assert c.get("/api/v1/work/review-assignments",headers=auth("reviewer","b",Role.COMPLIANCE)).status_code==503
    assert c.get("/api/v1/transactions/handovers",headers=auth("receiver")).status_code==503


def test_commercial_identity_lifecycle_readiness(api):
    from app.commercial_identity_readiness import assess
    c,sessions,engine=api
    j=make_journey(c);confirm(c,j);t=make_task(c,j)
    with sessions() as s:
        for user,org in (("reviewer","b"),("same-reviewer","a")):
            s.add(db.CommercialTaskReviewGrant(task_id=t,reviewer_id=user,reviewer_org_id=org,
                active=True,authority_ref="synthetic assignment"))
        s.commit()
    with engine.connect() as conn:
        report=assess(conn)
    assert report["active_commercial_admin_records"]==1
    assert report["active_commercial_admins_with_epoch"]==0
    assert report["active_commercial_admins_with_current_authority_record"]==0
    assert report["organizations_with_current_authority_pair"]==0
    assert report["readiness"]=="HOLD_NO_EXISTING_DUAL_CONTROL_PAIR"
    assert report["active_review_grants"]==2 and report["ineligible_active_review_grants"]==1
    assert report["identity_write_dependencies"]==16
    assert report["current_connection_direct_write_dependencies"] is None
    assert not report["production_authorized"] and not report["durable_token_revocation_qualified"]
    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET active=false WHERE id='reviewer'"))
        conn.execute(text("UPDATE users SET role='ADMIN' WHERE id='foreign'"))
        conn.execute(text("UPDATE users SET role='FOREST_FIELD' WHERE id='peer'"))
        report=assess(conn)
        assert report["active_commercial_admin_records"]==2
        assert report["active_commercial_admins_with_epoch"]==0
        assert report["active_commercial_admins_with_current_authority_record"]==0
        assert report["organizations_with_current_authority_pair"]==0
        assert report["ineligible_active_review_grants"]==2 and report["active_domain_role_mismatches"]==1
        assert report["readiness"]=="HOLD_NO_EXISTING_DUAL_CONTROL_PAIR"
        assert not report["independent_admin_authority_verified"] and not report["production_authorized"]
