"""Owner scope, independent documentary review and legacy fail-closed acceptance."""
from datetime import datetime, timezone
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("ARANYA_JWT_SECRET","synthetic-lot-test-key-0123456789")
from app import db, main, evidence_objects_api
from app.auth import Principal,Role,issue_token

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
        for user,org,role in [("owner","a","PRODUCER"),("peer","a","PRODUCER"),
            ("other","b","PRODUCER"),("admin","b","ADMIN"),("reviewer","b","COMPLIANCE"),
            ("same-reviewer","a","COMPLIANCE")]:
            s.add(db.UserRecord(id=user,organization_id=org,name=user,role=role,active=True,created_at=now))
        s.commit()
    monkeypatch.setattr(db,"engine",engine)
    monkeypatch.setattr(main,"SessionLocal",sessions)
    monkeypatch.setattr(evidence_objects_api,"SessionLocal",sessions)
    yield TestClient(main.app),sessions
    engine.dispose()

def test_owner_scope_and_review(api):
    c,sessions=api
    payload={"producer_id":"owner","product":"bamboo","quantity_kg":2,
        "origin_state":"MP","origin_district":"Jabalpur","source_type":"DECLARED"}
    assert c.post("/api/v1/lots",headers=auth(),json=payload|{"producer_id":"other"}).status_code==403
    result=c.post("/api/v1/lots",headers=auth(),json=payload)
    assert result.status_code==201,result.text
    lot=result.json()["id"]
    with sessions() as s:
        scope=s.get(db.CommercialLotScope,lot)
        assert (scope.organization_id,scope.owner_id)==("a","owner")
        # Historical record has no scope; never infer its owner.
        s.add(db.LotRecord(id="legacy",producer_id="owner",product="bamboo",quantity_kg=1,
            origin_state="MP",origin_district="Jabalpur",source_type="DECLARED",
            evidence_status="CLAIMED",regulatory_status="UNKNOWN",
            status="ELIGIBILITY_REVIEW",created_at=datetime.now(timezone.utc)))
        s.commit()
    assert c.get("/api/v1/lots/legacy",headers=auth()).status_code==404
    assert c.get("/api/v1/lots/"+lot,headers=auth()).status_code==200
    for h in (auth("peer"),auth("other","b"),auth("admin","b",Role.ADMIN)):
        for path in ("/api/v1/lots/"+lot,"/api/v1/lots/"+lot+"/evidence","/api/v1/audit/"+lot):
            assert c.get(path,headers=h).status_code==404,path
    path="/api/v1/lots/"+lot+"/evidence"
    ev={"evidence_type":"ORIGIN","source":"declaration","reference":"fixture://origin"}
    assert c.post(path,headers=auth("other","b"),json=ev).status_code==404
    res=c.post(path,headers=auth(),json=ev)
    assert res.status_code==201,res.text
    review="/api/v1/evidence/"+res.json()["id"]+"/verify"
    body={"status":"DOCUMENTED","verifier_note":"Synthetic documentary review"}
    reviewer=auth("reviewer","b",Role.COMPLIANCE)
    assert c.post(review,headers=reviewer,json=body).status_code==404
    assert c.post(review,headers=auth("admin","b",Role.ADMIN),json=body).status_code==404
    with sessions() as s:
        s.add(db.CommercialLotReviewGrant(lot_id=lot,reviewer_id="reviewer",
            reviewer_org_id="b",active=False,authority_ref="fixture-review"))
        s.add(db.CommercialLotReviewGrant(lot_id=lot,reviewer_id="same-reviewer",
            reviewer_org_id="a",active=True,authority_ref="fixture-review"))
        s.commit()
    assert c.post(review,headers=reviewer,json=body).status_code==404
    assert c.post(review,headers=auth("same-reviewer","a",Role.COMPLIANCE),json=body).status_code==404
    with sessions() as s:
        s.get(db.CommercialLotReviewGrant,(lot,"reviewer")).active=True
        s.commit()
    assert c.post(review,headers=reviewer,json=body|{"status":"AUTHORITY_VERIFIED"}).status_code==409
    assert c.post(review,headers=reviewer,json=body).status_code==200
    assert c.post(review,headers=reviewer,json=body).status_code==409
    with sessions() as s:
        s.get(db.CommercialLotReviewGrant,(lot,"reviewer")).active=False
        s.commit()
    assert c.post(review,headers=reviewer,json=body).status_code==404

def test_attachment_scope(api,monkeypatch):
    c,_=api
    result=c.post("/api/v1/lots",headers=auth(),json={"producer_id":"owner","product":"bamboo",
        "quantity_kg":1,"origin_state":"MP","origin_district":"Jabalpur","source_type":"DECLARED"})
    assert result.status_code==201
    lot=result.json()["id"]
    calls=[]
    monkeypatch.setattr(evidence_objects_api,"S3_BUCKET","synthetic-evidence")
    monkeypatch.setattr(evidence_objects_api,"S3_ACCESS_KEY","synthetic-access")
    monkeypatch.setattr(evidence_objects_api,"S3_SECRET_KEY","synthetic-secret")
    def store(key,data,kind,digest,object_id):
        calls.append(key)
        return f"s3://synthetic-evidence/{key}"
    monkeypatch.setattr(evidence_objects_api,"store_object",store)
    path="/api/v1/evidence-objects"
    params={"entity_id":lot,"evidence_type":"PHOTO"}
    files={"file":("fixture.txt",b"synthetic","text/plain")}
    assert c.post(path,params=params,files=files,headers=auth("other","b")).status_code==404
    assert not calls
    res=c.post(path,params=params,files=files,headers=auth())
    assert res.status_code==201,res.text
    assert len(calls)==1
    obj=path+"/"+res.json()["id"]
    assert c.get(obj,headers=auth()).status_code==200
    assert c.get(obj,headers=auth("other","b")).status_code==404
