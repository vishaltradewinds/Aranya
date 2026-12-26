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
            "CREATE TABLE forest_identity_epochs (user_id TEXT PRIMARY KEY,epoch INTEGER,last_request_id TEXT,binding_sha256 TEXT)",
            "CREATE TABLE forest_identity_bindings (user_id TEXT PRIMARY KEY,binding_sha256 TEXT,request_id TEXT,action TEXT)",
            "CREATE TABLE forest_identity_receipts (request_id TEXT PRIMARY KEY,target_id TEXT,action TEXT,request_digest TEXT,result_digest TEXT,before_epoch INTEGER,after_epoch INTEGER,executed_at INTEGER)",
            "CREATE TABLE forest_identity_requests (id TEXT PRIMARY KEY,organization_id TEXT,target_id TEXT,action TEXT,target_role TEXT,request_digest TEXT,binding_sha256 TEXT)",
            "CREATE TABLE forest_identity_proofs (request_id TEXT PRIMARY KEY,user_id TEXT,binding_sha256 TEXT,action TEXT,revoked BOOLEAN,verified_at INTEGER,valid_until INTEGER)",
            "INSERT INTO organizations VALUES ('org','COMMERCIAL'),('forest','FOREST_DEPARTMENT')",
            "INSERT INTO users VALUES ('user','org','PRODUCER',true),('field','forest','FOREST_FIELD',true)",
            "INSERT INTO commercial_identity_epochs VALUES ('user',3),('field',3)",
            "INSERT INTO commercial_identity_bindings VALUES ('user','binding','r')",
            "INSERT INTO commercial_identity_requests VALUES ('r','INVITE','user','org','binding','PRODUCER','digest')",
            "INSERT INTO commercial_identity_execution_receipts VALUES ('r','user','digest',NULL,0)",
            "INSERT INTO commercial_identity_enrollment_proofs VALUES ('r','binding',false,datetime('now','-1 day'),datetime('now','+1 day'))",
            "INSERT INTO forest_identity_epochs VALUES ('field',2,'forest-r','"+ "a"*64 +"')",
            "INSERT INTO forest_identity_bindings VALUES ('field','"+ "a"*64 +"','forest-enroll','ENROLL')",
            "INSERT INTO forest_identity_receipts VALUES ('forest-r','field','REACTIVATE','"+ "b"*64 +"','"+ "c"*64 +"',1,2,0)",
            "INSERT INTO forest_identity_requests VALUES ('forest-r','forest','field','REACTIVATE','FOREST_FIELD','"+ "b"*64 +"','"+ "a"*64 +"')",
            "INSERT INTO forest_identity_proofs VALUES ('forest-r','field','"+ "a"*64 +"','REACTIVATE',false,0,4102444800)",
        ): c.exec_driver_sql(sql)
        yield c
    engine.dispose()

def test_canonical_resolution(db):
    row=resolve_current(db,"user","org","economy")
    assert row.epoch==3 and row.active and row.role.value=="PRODUCER"
    assert resolve_current(db,"user","forest","economy") is None
    forest=resolve_current(db,"field","forest","forest")
    assert forest is not None and forest.epoch==2 and forest.role.value=="FOREST_FIELD"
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
    with pytest.raises(RuntimeError,match="unavailable"):
        resolve_current(db,"user","org","economy")


def _forest_identity_store():
    from sqlalchemy.orm import sessionmaker
    engine=create_engine("sqlite://")
    now=int(time.time())
    binding="a"*64
    with engine.begin() as c:
        for sql in (
            "CREATE TABLE organizations (id TEXT PRIMARY KEY,org_type TEXT)",
            "CREATE TABLE users (id TEXT PRIMARY KEY,organization_id TEXT,role TEXT,active BOOLEAN)",
            "CREATE TABLE forest_identity_epochs (user_id TEXT PRIMARY KEY,epoch INTEGER,last_request_id TEXT,binding_sha256 TEXT)",
            "CREATE TABLE forest_identity_bindings (user_id TEXT PRIMARY KEY,binding_sha256 TEXT,request_id TEXT,action TEXT)",
            "CREATE TABLE forest_identity_receipts (request_id TEXT PRIMARY KEY,target_id TEXT,action TEXT,request_digest TEXT,result_digest TEXT,before_epoch INTEGER,after_epoch INTEGER,executed_at INTEGER)",
            "CREATE TABLE forest_identity_requests (id TEXT PRIMARY KEY,organization_id TEXT,target_id TEXT,initiator_id TEXT,initiator_authority_id TEXT,action TEXT,target_role TEXT,authority_function TEXT,expected_epoch INTEGER,binding_sha256 TEXT,request_digest TEXT,created_at INTEGER,expires_at INTEGER)",
            "CREATE TABLE forest_identity_proofs (request_id TEXT PRIMARY KEY,user_id TEXT,binding_sha256 TEXT,provider_evidence_sha256 TEXT,action TEXT,verified_at INTEGER,valid_until INTEGER,revoked BOOLEAN)",
            "INSERT INTO organizations VALUES ('forest-org','FOREST_DEPARTMENT')",
            "INSERT INTO users VALUES ('field-user','forest-org','FOREST_FIELD',1)",
        ):
            c.exec_driver_sql(sql)
        values=dict(binding=binding,digest="b"*64,result="c"*64,proof="d"*64,
                    now=now,created=now-10,expires=now+100,valid=now+180)
        for sql in (
            "INSERT INTO forest_identity_epochs VALUES ('field-user',2,'reactivate-request',:binding)",
            "INSERT INTO forest_identity_bindings VALUES ('field-user',:binding,'enroll-request','ENROLL')",
            "INSERT INTO forest_identity_receipts VALUES ('reactivate-request','field-user','REACTIVATE',:digest,:result,1,2,:now)",
            "INSERT INTO forest_identity_requests VALUES ('reactivate-request','forest-org','field-user','hq-user','hq-authority','REACTIVATE','FOREST_FIELD','REQUEST',1,:binding,:digest,:created,:expires)",
            "INSERT INTO forest_identity_proofs VALUES ('reactivate-request','field-user',:binding,:proof,'REACTIVATE',:now,:valid,0)",
        ):
            c.execute(text(sql),values)
    return engine,sessionmaker(bind=engine)

def _forest_token(key,now):
    issuer="https://forest-issuer.example.test"
    return jwt.encode(dict(sub="field-user",org="forest-org",role="FOREST_FIELD",
        domain="forest",epoch=2,iat=now,exp=now+120,iss=issuer,
        aud=AUDIENCES["forest"]),key,algorithm="EdDSA",headers={"kid":"forest-k1"})

def test_canonical_forest_resolution_tracks_current_receipt_and_proof():
    engine,_=_forest_identity_store()
    try:
        with engine.connect() as c:
            row=resolve_current(c,"field-user","forest-org","forest")
            assert row.user_id=="field-user" and row.epoch==2 and row.active
            c.execute(text("UPDATE forest_identity_epochs SET epoch=1 WHERE user_id='field-user'"))
            assert resolve_current(c,"field-user","forest-org","forest") is None
            c.execute(text("UPDATE forest_identity_epochs SET epoch=2 WHERE user_id='field-user'"))
            c.execute(text("UPDATE forest_identity_proofs SET revoked=1"))
            assert resolve_current(c,"field-user","forest-org","forest") is None
            c.execute(text("UPDATE forest_identity_proofs SET revoked=0"))
            c.execute(text("UPDATE users SET active=0 WHERE id='field-user'"))
            assert resolve_current(c,"field-user","forest-org","forest") is None
            c.execute(text("UPDATE users SET active=1,role='ADMIN' WHERE id='field-user'"))
            assert resolve_current(c,"field-user","forest-org","forest") is None
            c.execute(text("UPDATE users SET role='FOREST_FIELD'"))
            c.execute(text("UPDATE organizations SET org_type='COMMERCIAL'"))
            assert resolve_current(c,"field-user","forest-org","forest") is None
    finally:
        engine.dispose()

def test_mounted_forest_auth_uses_managed_epoch_verifier_in_staging(monkeypatch):
    from fastapi import HTTPException
    from fastapi.security import HTTPAuthorizationCredentials
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    import app.db as db_module
    from app.auth import current_forest_principal
    engine,SessionLocal=_forest_identity_store()
    key=Ed25519PrivateKey.generate()
    issuer="https://forest-issuer.example.test"
    monkeypatch.setattr(db_module,"SessionLocal",SessionLocal)
    monkeypatch.setenv("ARANYA_ENV","staging")
    monkeypatch.setenv("ARANYA_FOREST_IDENTITY_ISSUER",issuer)
    monkeypatch.setenv("ARANYA_FOREST_IDENTITY_VERIFY_KEYS",
                       __import__("json").dumps({"forest-k1":key.public_key().public_bytes_raw().hex()}))
    token=_forest_token(key,int(time.time()))
    try:
        principal=current_forest_principal(HTTPAuthorizationCredentials(scheme="Bearer",credentials=token))
        assert principal.identity_epoch==2 and principal.session_expires>int(time.time())
        with engine.begin() as c:
            c.execute(text("UPDATE forest_identity_epochs SET epoch=3 WHERE user_id='field-user'"))
        with pytest.raises(HTTPException) as denied:
            current_forest_principal(HTTPAuthorizationCredentials(scheme="Bearer",credentials=token))
        assert denied.value.status_code==401
    finally:
        engine.dispose()

def test_managed_forest_auth_never_falls_back_to_legacy_token(monkeypatch):
    from fastapi import HTTPException
    from fastapi.security import HTTPAuthorizationCredentials
    from app.auth import current_forest_principal,issue_token,Principal,Role
    monkeypatch.setenv("ARANYA_ENV","staging")
    monkeypatch.delenv("ARANYA_FOREST_IDENTITY_ISSUER",raising=False)
    monkeypatch.delenv("ARANYA_FOREST_IDENTITY_VERIFY_KEYS",raising=False)
    legacy=issue_token(Principal("field-user","forest-org",Role.FOREST_FIELD))
    with pytest.raises(HTTPException) as denied:
        current_forest_principal(HTTPAuthorizationCredentials(scheme="Bearer",credentials=legacy))
    assert denied.value.status_code==503
