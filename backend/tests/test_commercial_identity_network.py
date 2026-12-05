"""Current identity and tenant-bound network acceptance using a fresh DB."""
from datetime import datetime, timezone
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("ARANYA_JWT_SECRET", "synthetic-commercial-test-key-0123456789")
from app import db, main, network_api
from app.auth import Principal, Role, issue_token


def headers(user="alice", org="a", role=Role.FPO):
    return {"Authorization":"Bearer "+issue_token(Principal(user,org,role))}


@pytest.fixture
def api(monkeypatch):
    engine=create_engine("sqlite://",poolclass=StaticPool,connect_args={"check_same_thread":False})
    db.Base.metadata.create_all(engine)
    sessions=sessionmaker(bind=engine,expire_on_commit=False)
    now=datetime.now(timezone.utc)
    with sessions() as session:
        for org,kind in [("a","COMMERCIAL"),("b","COMMERCIAL"),("forest","FOREST_DEPARTMENT")]:
            session.add(db.OrganizationRecord(id=org,name=org,org_type=kind,created_at=now))
        session.flush()
        for user,org,role,active in [
            ("alice","a","FPO",True),("bob","b","FPO",True),
            ("admin-b","b","ADMIN",True),("inactive","a","FPO",False),
            ("misplaced","forest","FPO",True),
        ]:
            session.add(db.UserRecord(id=user,organization_id=org,name=user,role=role,active=active,created_at=now))
        session.commit()
    monkeypatch.setattr(db,"engine",engine)
    monkeypatch.setattr(network_api,"SessionLocal",sessions)
    yield TestClient(main.app),engine
    engine.dispose()


@pytest.mark.parametrize("auth,status",[
    ({},401),(headers("unknown"),403),(headers("inactive"),403),
    (headers("alice","b"),403),(headers(role=Role.ADMIN),403),
    (headers("misplaced","forest"),403),(headers(role=Role.FOREST_FIELD),403),
])
def test_current_identity_required(api,auth,status):
    c,_=api
    for path in ("/api/v1/networks","/api/v1/lots/unknown",
                 "/api/v1/journeys/unknown","/api/v1/work/tasks/unknown",
                 "/api/v1/evidence-objects/unknown"):
        assert c.get(path,headers=auth).status_code==status,path
    assert c.post("/api/v1/transactions/settlements/unknown/accept",headers=auth).status_code==status


def create(c,auth,name,**extra):
    return c.post("/api/v1/networks",headers=auth,json={
        "name":name,"network_type":"FPO","capabilities":["honey"],"needs":["honey"],**extra})


def test_network_scope_and_revocation(api):
    c,engine=api
    a=headers(); b=headers("bob","b"); admin=headers("admin-b","b",Role.ADMIN)
    assert create(c,a,"forged",organization_id="b").status_code==403
    first=create(c,a,"network A"); second=create(c,a,"network AA")
    foreign=create(c,b,"network B")
    assert first.status_code==second.status_code==foreign.status_code==201
    one,two,other=[r.json()["id"] for r in (first,second,foreign)]
    assert first.json()["organization_id"]=="a"
    assert {r["id"] for r in c.get("/api/v1/networks",headers=a).json()}=={one,two}
    assert c.get("/api/v1/networks/"+other,headers=a).status_code==404
    assert c.get("/api/v1/networks/"+one,headers=admin).status_code==404
    assert {r["network"]["id"] for r in c.get("/api/v1/networks/"+one+"/matches",headers=a).json()}=={two}
    assert c.get("/api/v1/networks/"+other+"/matches",headers=a).status_code==404
    link="/api/v1/networks/"+one+"/links"
    assert c.post(link,headers=a,json={"target_network_id":other,"relation":"SUPPLY"}).status_code==404
    assert c.post(link,headers=a,json={"target_network_id":one,"relation":"SUPPLY"}).status_code==409
    assert c.post(link,headers=a,json={"target_network_id":two,"relation":"SUPPLY","evidence_id":"unknown"}).status_code==409
    assert c.post(link,headers=a,json={"target_network_id":two,"relation":"SUPPLY"}).status_code==201
    with engine.begin() as conn:
        conn.execute(text("UPDATE users SET active=false WHERE id='alice'"))
    assert c.get("/api/v1/networks",headers=a).status_code==403
    assert create(c,a,"revoked").status_code==403
