"""Isolated HTTP read contract using canonical ORM tables, no live routes."""
from datetime import datetime,timezone,timedelta
import time
import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine,text
from sqlalchemy.pool import StaticPool
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from app.db import Base
from app.commercial_identity_token import verification_keys,ISSUER,AUDIENCE
from app.department_token import KEY_ID
from app.commercial_identity_admin_read import make_identity_read_router

@pytest.fixture
def lab():
    engine=create_engine("sqlite://",poolclass=StaticPool,connect_args={"check_same_thread":False})
    Base.metadata.create_all(engine)
    now=datetime.now(timezone.utc)
    start=(now-timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    end=(now+timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    with engine.begin() as c:
        for org in ("o","foreign"):
            c.execute(text("INSERT INTO organizations VALUES (:id,:id,'COMMERCIAL',:start)"),{"id":org,"start":start})
        for uid,org,role in (("admin","o","ADMIN"),("second","o","ADMIN"),("target","o","PRODUCER"),("other","foreign","ADMIN")):
            c.execute(text("INSERT INTO users (id,organization_id,name,role,active,created_at) VALUES (:id,:org,:id,:role,true,:start)"),
                {"id":uid,"org":org,"role":role,"start":start})
        c.exec_driver_sql("INSERT INTO commercial_identity_epochs VALUES ('admin',3)")
        c.execute(text("""INSERT INTO commercial_identity_authorities
            (id,user_id,organization_id,authority_ref,scope,valid_from,valid_until,active)
            VALUES ('g','admin','o','qualified','REVOKE',:start,:end,true)"""),{"start":start,"end":end})
        for rid,org,initiator,ref,action in (
            ("visible","o","admin","qualified","REVOKE"),
            ("different-ref","o","admin","other","REVOKE"),
            ("different-action","o","admin","qualified","ACTIVATE"),
            ("foreign","foreign","other","qualified","REVOKE")):
            c.execute(text("""INSERT INTO commercial_identity_requests
              (id,organization_id,initiator_id,target_id,action,expected_epoch,authority_ref,request_digest,created_at,expires_at)
              VALUES (:id,:org,:initiator,'target',:action,0,:ref,:d,:start,:end)"""),
              {"id":rid,"org":org,"initiator":initiator,"action":action,"ref":ref,"d":"a"*64,"start":start,"end":end})
        c.execute(text("INSERT INTO commercial_identity_approvals VALUES ('visible','second',:d,:start)"),{"d":"a"*64,"start":start})
        c.execute(text("INSERT INTO commercial_identity_execution_receipts VALUES ('visible','target',:d,:result,0,1,:start)"),{"d":"a"*64,"result":"b"*64,"start":start})
    key=Ed25519PrivateKey.generate()
    trust=verification_keys(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex())
    app=FastAPI();app.include_router(make_identity_read_router(engine,trust))
    def headers(**changes):
        stamp=int(time.time())
        claims=dict(sub="admin",org="o",role="ADMIN",epoch=3,iat=stamp,exp=stamp+120,iss=ISSUER,aud=AUDIENCE)
        claims.update(changes)
        return {"Authorization":"Bearer "+jwt.encode(claims,key,algorithm="EdDSA",headers={"kid":KEY_ID})}
    yield TestClient(app),engine,headers
    engine.dispose()

def test_scoped_list_and_receipt(lab):
    client,_,headers=lab
    response=client.get("/api/v1/identity/requests",headers=headers())
    assert response.status_code==200
    body=response.json()
    assert body["mutation_enabled"] is False
    assert [x["id"] for x in body["requests"]]==["visible"]
    assert body["requests"][0]["state"]=="EXECUTED"
    receipt=client.get("/api/v1/identity/requests/visible/receipt",headers=headers())
    assert receipt.status_code==200 and receipt.json()["after_epoch"]==1

@pytest.mark.parametrize("rid",["foreign","different-ref","different-action","missing"])
def test_hidden_receipts(lab,rid):
    client,_,headers=lab
    assert client.get(f"/api/v1/identity/requests/{rid}/receipt",headers=headers()).status_code==404

@pytest.mark.parametrize("change,status",[
    ({"epoch":2},403),({"org":"foreign"},403),({"role":"PRODUCER"},403),
    ({"aud":"foreign"},401),({"sub":"missing"},403)])
def test_bad_claims(lab,change,status):
    client,_,headers=lab
    assert client.get("/api/v1/identity/requests",headers=headers(**change)).status_code==status

@pytest.mark.parametrize("sql",[
    "UPDATE users SET active=false WHERE id='admin'",
    "UPDATE commercial_identity_epochs SET epoch=4 WHERE user_id='admin'",
    "UPDATE commercial_identity_authorities SET active=false",
    "UPDATE commercial_identity_authorities SET valid_from='1999-01-01',valid_until='2000-01-01'",
])
def test_current_authority_rechecked(lab,sql):
    client,engine,headers=lab
    with engine.begin() as c:
        c.exec_driver_sql(sql)
    assert client.get("/api/v1/identity/requests",headers=headers()).status_code==403

def test_no_mutation_or_unauthenticated_access(lab):
    client,_,headers=lab
    assert client.get("/api/v1/identity/requests").status_code==401
    assert client.post("/api/v1/identity/requests",headers=headers(),json={}).status_code==405
    assert client.post("/api/v1/identity/requests/visible/execution",headers=headers()).status_code==404
