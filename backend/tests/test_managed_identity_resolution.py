"""Read-only SQL contract using disposable SQLite; PostgreSQL qualification pending."""
import time
import jwt
import pytest
from sqlalchemy import create_engine,text
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.managed_identity_resolution import resolve_current,make_resolver
from app.managed_identity_token import trust_snapshot,verify_session,AUDIENCES

@pytest.fixture
def db():
    engine=create_engine("sqlite://")
    with engine.begin() as c:
        for sql in (
            "CREATE TABLE organizations (id TEXT PRIMARY KEY,org_type TEXT)",
            "CREATE TABLE users (id TEXT PRIMARY KEY,organization_id TEXT,role TEXT,active BOOLEAN)",
            "CREATE TABLE commercial_identity_epochs (user_id TEXT PRIMARY KEY,epoch INTEGER)",
            "CREATE TABLE commercial_identity_bindings (user_id TEXT PRIMARY KEY,binding TEXT,request_id TEXT)",
            "CREATE TABLE commercial_identity_requests (id TEXT PRIMARY KEY,action TEXT,target_id TEXT,organization_id TEXT,identity_binding TEXT,target_role TEXT,request_digest TEXT)",
            "CREATE TABLE commercial_identity_execution_receipts (request_id TEXT PRIMARY KEY,target_id TEXT,request_digest TEXT,before_epoch INTEGER,after_epoch INTEGER)",
            "CREATE TABLE commercial_identity_enrollment_proofs (request_id TEXT PRIMARY KEY,binding TEXT,revoked BOOLEAN,verified_at TEXT,valid_until TEXT)",
            "INSERT INTO organizations VALUES ('org','COMMERCIAL'),('forest','FOREST_DEPARTMENT')",
            "INSERT INTO users VALUES ('user','org','PRODUCER',true),('field','forest','FOREST_FIELD',true)",
            "INSERT INTO commercial_identity_epochs VALUES ('user',3),('field',3)",
            "INSERT INTO commercial_identity_bindings VALUES ('user','binding','r')",
            "INSERT INTO commercial_identity_requests VALUES ('r','INVITE','user','org','binding','PRODUCER','digest')",
            "INSERT INTO commercial_identity_execution_receipts VALUES ('r','user','digest',NULL,0)",
            "INSERT INTO commercial_identity_enrollment_proofs VALUES ('r','binding',false,datetime('now','-1 day'),datetime('now','+1 day'))",
        ): c.exec_driver_sql(sql)
        yield c
    engine.dispose()

def test_canonical_resolution(db):
    row=resolve_current(db,"user","org","economy")
    assert row.epoch==3 and row.active and row.role.value=="PRODUCER"
    assert resolve_current(db,"user","forest","economy") is None
    assert resolve_current(db,"field","forest","forest") is None
    assert resolve_current(db,"field","forest","economy") is None

@pytest.mark.parametrize("sql",[
    "UPDATE users SET active=false WHERE id='user'",
    "UPDATE users SET role='ADMIN' WHERE id='user'",
    "UPDATE organizations SET org_type='FOREST_DEPARTMENT' WHERE id='org'",
    "DELETE FROM commercial_identity_epochs WHERE user_id='user'",
    "UPDATE commercial_identity_enrollment_proofs SET revoked=true",
    "UPDATE commercial_identity_enrollment_proofs SET valid_until=datetime('now','-1 second')",
    "UPDATE commercial_identity_enrollment_proofs SET verified_at=datetime('now','+1 day')",
    "UPDATE commercial_identity_requests SET organization_id='forest'",
    "UPDATE commercial_identity_execution_receipts SET request_digest='other'",
    "UPDATE commercial_identity_bindings SET binding='other'",
    "UPDATE commercial_identity_execution_receipts SET before_epoch=0",
])
def test_denied_inconsistent_current_account(db,sql):
    db.exec_driver_sql(sql)
    assert resolve_current(db,"user","org","economy") is None

def test_real_signed_epoch_invalidation(db):
    k=Ed25519PrivateKey.generate()
    issuer="https://issuer.example.test"
    trust=trust_snapshot(issuer,"economy",{"k1":k.public_key().public_bytes_raw().hex()})
    now=int(time.time())
    token=jwt.encode(dict(sub="user",org="org",role="PRODUCER",domain="economy",epoch=3,
                          iat=now,exp=now+120,iss=issuer,aud=AUDIENCES["economy"]),
                     k,algorithm="EdDSA",headers={"kid":"k1"})
    assert verify_session(token,trust,make_resolver(db)).identity_epoch==3
    db.execute(text("UPDATE commercial_identity_epochs SET epoch=4 WHERE user_id='user'"))
    with pytest.raises(ValueError):verify_session(token,trust,make_resolver(db))

def test_missing_schema_fails_closed(db):
    db.exec_driver_sql("DROP TABLE commercial_identity_epochs")
    with pytest.raises(ValueError,match="unavailable"):
        resolve_current(db,"user","org","economy")
