"""Epoch-aware shared identity boundary, explicit isolated profile only."""
import time
import jwt,pytest
from fastapi import FastAPI,HTTPException,Depends,Response
from fastapi.testclient import TestClient
from sqlalchemy import create_engine,text
from sqlalchemy.pool import StaticPool
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from app.auth import Principal,Role,current_principal
from app.commercial_identity import assert_current_commercial_identity,require_active_permission
from app.commercial_identity_session_lab import make_epoch_principal
from app.commercial_identity_token import ISSUER,AUDIENCE,verification_keys
from app.department_token import KEY_ID
from app.ai_api import router
from app import db

@pytest.fixture
def lab(monkeypatch):
    engine=create_engine("sqlite://",poolclass=StaticPool,connect_args={"check_same_thread":False})
    with engine.begin() as c:
        c.exec_driver_sql("CREATE TABLE organizations(id text primary key,org_type text)")
        c.exec_driver_sql("CREATE TABLE users(id text primary key,organization_id text,role text,active boolean)")
        c.exec_driver_sql("CREATE TABLE commercial_identity_epochs(user_id text primary key,epoch integer)")
        c.exec_driver_sql("INSERT INTO organizations VALUES ('o','COMMERCIAL'),('f','FOREST_DEPARTMENT')")
        c.exec_driver_sql("INSERT INTO users VALUES ('u','o','PRODUCER',true)")
        c.exec_driver_sql("INSERT INTO commercial_identity_epochs VALUES ('u',3)")
    monkeypatch.setattr(db,"engine",engine)
    key=Ed25519PrivateKey.generate()
    trust=verification_keys(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex())
    app=FastAPI()
    app.include_router(router)
    app.dependency_overrides[current_principal]=make_epoch_principal(trust)
    @app.post("/transaction-check")
    def transaction(principal:Principal=require_active_permission("work:update")):
        with engine.begin() as c:
            assert_current_commercial_identity(c,principal,lock=True)
        return {"epoch":principal.identity_epoch}
    def headers(**changes):
        now=int(time.time())
        claims=dict(sub="u",org="o",role="PRODUCER",epoch=3,iat=now,exp=now+120,iss=ISSUER,aud=AUDIENCE)
        claims.update(changes)
        return {"Authorization":"Bearer "+jwt.encode(claims,key,algorithm="EdDSA",headers={"kid":KEY_ID})}
    yield TestClient(app),engine,headers
    engine.dispose()

def test_actual_commercial_session_revocation(lab):
    client,engine,headers=lab
    old=headers()
    assert client.get("/api/v1/ai/session",headers=old).status_code==200
    assert client.post("/transaction-check",headers=old).json()=={"epoch":3}
    with engine.begin() as c:
        c.exec_driver_sql("UPDATE users SET active=false")
        c.exec_driver_sql("UPDATE commercial_identity_epochs SET epoch=4")
    assert client.get("/api/v1/ai/session",headers=old).status_code==403
    with engine.begin() as c:
        c.exec_driver_sql("UPDATE users SET active=true")
        c.exec_driver_sql("UPDATE commercial_identity_epochs SET epoch=5")
    assert client.get("/api/v1/ai/session",headers=old).status_code==403
    assert client.post("/transaction-check",headers=old).status_code==403
    assert client.get("/api/v1/ai/session",headers=headers(epoch=5)).status_code==200

@pytest.mark.parametrize("changes,status",[
    ({"epoch":2},403),({"epoch":4},403),({"epoch":True},401),
    ({"org":"f"},403),({"role":"ADMIN"},403),({"role":"FOREST_FIELD"},401),
    ({"aud":"wrong"},401),({"exp":1},401)])
def test_epoch_profile_denials(lab,changes,status):
    client,_,headers=lab
    assert client.get("/api/v1/ai/session",headers=headers(**changes)).status_code==status

def test_no_legacy_fallback(lab):
    client,_,_=lab
    from app.auth import issue_token
    token=issue_token(Principal("u","o",Role.PRODUCER))
    assert client.get("/api/v1/ai/session",headers={"Authorization":"Bearer "+token}).status_code==401
    assert client.get("/api/v1/ai/session").status_code==401

@pytest.mark.parametrize("sql",[
    "DELETE FROM commercial_identity_epochs",
    "UPDATE commercial_identity_epochs SET epoch=4",
    "UPDATE users SET active=false",
    "UPDATE users SET role='BUYER'",
])
def test_transaction_recheck(lab,sql):
    _,engine,_=lab
    principal=Principal("u","o",Role.PRODUCER,3,int(time.time())+120)
    with engine.begin() as c:
        assert_current_commercial_identity(c,principal,lock=True)
        c.exec_driver_sql(sql)
        with pytest.raises(HTTPException) as exc:
            assert_current_commercial_identity(c,principal,lock=True)
        assert exc.value.status_code==403

@pytest.mark.parametrize("epoch,expiry",[(3,None),(None,1),(True,2147483647),(3,1)])
def test_incomplete_or_expired_epoch_principal(lab,epoch,expiry):
    _,engine,_=lab
    with engine.connect() as c:
        with pytest.raises(HTTPException) as exc:
            assert_current_commercial_identity(c,Principal("u","o",Role.PRODUCER,epoch,expiry),lock=True)
        assert exc.value.status_code==403

def test_legacy_boundary_unchanged_for_existing_lab(lab):
    _,engine,_=lab
    with engine.connect() as c:
        assert_current_commercial_identity(c,Principal("u","o",Role.PRODUCER))


@pytest.mark.parametrize("operation",["transition","review","handover"])
def test_legacy_restricted_adapter_denies_epoch_session(operation):
    from types import SimpleNamespace
    from app.commercial_transition_runtime import execute_transition,execute_review,execute_handover
    runtime=SimpleNamespace(commercial_writer_passwords=("unused",),commercial_review_passwords=("unused",),
                            commercial_handover_passwords=("unused",))
    principal=Principal("u","o",Role.PRODUCER,3,int(time.time())+120)
    with pytest.raises(HTTPException) as exc:
        if operation=="transition":
            execute_transition(runtime,principal,"task","ACCEPTED")
        elif operation=="review":
            execute_review(runtime,principal,"outcome","a"*64,"synthetic")
        else:
            execute_handover(runtime,principal,"handover","a"*64,"synthetic")
    assert exc.value.status_code==503

def test_network_transaction_rechecks_identity(lab,monkeypatch):
    from sqlalchemy.orm import sessionmaker
    from app import network_api
    _,engine,_=lab
    monkeypatch.setattr(network_api,"SessionLocal",sessionmaker(bind=engine))
    principal=Principal("u","o",Role.PRODUCER,3,int(time.time())+120)
    with engine.begin() as c:
        c.exec_driver_sql("UPDATE commercial_identity_epochs SET epoch=4")
    for fn in (lambda:network_api.list_networks(principal=principal),
               lambda:network_api.get_network("missing",principal=principal),
               lambda:network_api.matches("missing",principal=principal)):
        with pytest.raises(HTTPException) as exc:
            fn()
        assert exc.value.status_code==403


def test_epoch_read_profile_existing_commercial_routes(lab,monkeypatch):
    from app.runtime_config import RuntimeConfig
    from app.commercial_identity_session_lab import install_read_profile
    from app.auth import current_principal
    from app.ai_api import router as ai_router
    from app.network_api import router as network_router
    from sqlalchemy.orm import sessionmaker
    from app import network_api
    _,engine,_=lab
    key=Ed25519PrivateKey.generate()
    raw=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()
    runtime=RuntimeConfig("test","postgresql+psycopg://aranya_lab:fixture@db/aranya_lab",
        True,False,True,"combined_lab",commercial_epoch_read_key=raw)
    app=FastAPI()
    app.include_router(ai_router)
    app.include_router(network_router)
    monkeypatch.setattr(network_api,"SessionLocal",sessionmaker(bind=engine))
    install_read_profile(app,runtime)
    now=int(time.time())
    claims=dict(sub="u",org="o",role="PRODUCER",epoch=3,iat=now,exp=now+120,iss=ISSUER,aud=AUDIENCE)
    h={"Authorization":"Bearer "+jwt.encode(claims,key,algorithm="EdDSA",headers={"kid":KEY_ID})}
    with TestClient(app) as client:
        response=client.get("/api/v1/ai/session",headers=h)
        assert response.status_code==200
        assert response.json()=={"user_id":"u","organization_id":"o","role":"PRODUCER",
                                 "access_profile":"EPOCH_READ_ONLY","mutation_enabled":False,"session_expires":now+120}
        assert client.post("/api/v1/networks",headers=h,json={"name":"Synthetic","network_type":"FPO"}).status_code==503
        assert client.post("/api/v1/ai/understand",headers=h,json={"message":"synthetic"}).status_code==503
        from app.auth import issue_token
        old=issue_token(Principal("u","o",Role.PRODUCER))
        assert client.get("/api/v1/ai/session",headers={"Authorization":"Bearer "+old}).status_code==401
        with engine.begin() as c:
            c.exec_driver_sql("UPDATE commercial_identity_epochs SET epoch=4")
        assert client.get("/api/v1/ai/session",headers=h).status_code==403
    with pytest.raises(RuntimeError):
        install_read_profile(app,runtime)


@pytest.mark.parametrize("override",[
    {"ARANYA_ENV":"production"},
    {"ARANYA_INTEGRATED_LAB":"false"},
    {"ARANYA_SIMULATION":"false"},
    {"ARANYA_LAB_COMMERCIAL_EPOCH_READ_KEY":"bad"},
    {"ARANYA_SYNTHETIC_READ_VERIFY_KEY":"a"*64},
    {"ARANYA_LAB_COMMERCIAL_MEDIATION":"true","ARANYA_LAB_COMMERCIAL_WRITER_A":"b"*64,"ARANYA_LAB_COMMERCIAL_WRITER_B":"c"*64},
])
def test_runtime_epoch_read_profile_rejects_conflicts(override):
    from app.runtime_config import load_runtime
    env={"ARANYA_ENV":"test","ARANYA_INTEGRATED_LAB":"true","ARANYA_SIMULATION":"true",
         "DATABASE_URL":"postgresql+psycopg://aranya_lab:fixture@db/aranya_lab",
         "ARANYA_JWT_SECRET":"a"*32,"ARANYA_LAB_COMMERCIAL_EPOCH_READ_KEY":"a"*64}
    assert load_runtime(env).commercial_epoch_read_key=="a"*64
    with pytest.raises(RuntimeError):
        load_runtime({**env,**override})


@pytest.mark.parametrize("operation,prefix", [("transition","ART"),("review","ARO"),("handover","ARH")])
def test_epoch_write_fixture_configuration(operation,prefix):
    from app.runtime_config import load_runtime
    env={"ARANYA_ENV":"test","ARANYA_INTEGRATED_LAB":"true","ARANYA_SIMULATION":"true",
         "DATABASE_URL":"postgresql+psycopg://aranya_lab:fixture@db/aranya_lab",
         "ARANYA_JWT_SECRET":"a"*32,"ARANYA_LAB_COMMERCIAL_EPOCH_READ_KEY":"a"*64,
         "ARANYA_LAB_EPOCH_WRITE_OPERATION":operation,"ARANYA_LAB_EPOCH_WRITE_OBJECT":prefix+"-ABCDEF123456",
         "ARANYA_LAB_EPOCH_WRITE_PASSWORD":"b"*64}
    runtime=load_runtime(env)
    assert runtime.commercial_epoch_write_fixture==(operation,prefix+"-ABCDEF123456","b"*64)
    assert "b"*64 not in repr(runtime)
    for invalid in ({"ARANYA_LAB_EPOCH_WRITE_OBJECT":"other"},{"ARANYA_LAB_EPOCH_WRITE_PASSWORD":"bad"},
                    {"ARANYA_LAB_EPOCH_WRITE_OPERATION":"unknown"},{"ARANYA_LAB_COMMERCIAL_EPOCH_READ_KEY":""}):
        with pytest.raises(RuntimeError):
            load_runtime({**env,**invalid})

def test_epoch_fixture_exact_route_gate(lab):
    from app.runtime_config import RuntimeConfig
    from app.commercial_identity_session_lab import install_read_profile
    from app.commercial_identity import require_active_permission
    from app.auth import current_principal
    _,_,_=lab
    key=Ed25519PrivateKey.generate()
    raw=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()
    runtime=RuntimeConfig("test","postgresql+psycopg://aranya_lab:fixture@db/aranya_lab",
        True,False,True,"combined_lab",commercial_epoch_read_key=raw,
        commercial_epoch_write_fixture=("transition","ART-ABCDEF123456","b"*64))
    app=FastAPI()
    @app.post("/api/v1/work/tasks/{task_id}/state")
    def transition(task_id:str,principal:Principal=require_active_permission("work:update")):
        return {"epoch":principal.identity_epoch}
    @app.post("/api/v1/work/tasks")
    def create(principal:Principal=require_active_permission("work:create")):
        return {"unexpected":True}
    install_read_profile(app,runtime)
    now=int(time.time())
    claims=dict(sub="u",org="o",role="PRODUCER",epoch=3,iat=now,exp=now+120,iss=ISSUER,aud=AUDIENCE)
    h={"Authorization":"Bearer "+jwt.encode(claims,key,algorithm="EdDSA",headers={"kid":KEY_ID})}
    with TestClient(app) as client:
        assert client.post("/api/v1/work/tasks/ART-ABCDEF123456/state",headers=h).json()=={"epoch":3}
        assert client.post("/api/v1/work/tasks/ART-ABCDEF123457/state",headers=h).status_code==503
        assert client.post("/api/v1/work/tasks",headers=h).status_code==503
        assert client.post("/api/v1/work/tasks/ART-ABCDEF123456/state").status_code==401

@pytest.mark.parametrize("operation",["transition","review","handover"])
def test_epoch_adapter_exact_binding(operation,monkeypatch):
    from app.runtime_config import RuntimeConfig
    from app import commercial_transition_runtime as runtime_adapter
    actor,role,statement=runtime_adapter.EPOCH_WRITERS[operation]
    fixture_id={"transition":"ART","review":"ARO","handover":"ARH"}[operation]+"-ABCDEF123456"
    runtime=RuntimeConfig("test","postgresql+psycopg://aranya_lab:fixture@db/aranya_lab",
        True,False,True,"combined_lab",commercial_epoch_read_key="a"*64,
        commercial_epoch_write_fixture=(operation,fixture_id,"b"*64))
    principal=Principal(actor[0],actor[1],Role(actor[2]),3,int(time.time())+120)
    def execute(runtime,p,passwords,bindings,sql,params,expected,*,epoch_bound=False):
        assert epoch_bound and bindings=={actor:(role,0)} and sql is statement
        assert params["epoch"]==3 and params["expires"]==principal.session_expires
        assert passwords==("b"*64,)
        return expected
    monkeypatch.setattr(runtime_adapter,"_execute",execute)
    assert runtime_adapter._epoch_execute(runtime,principal,operation,fixture_id,{},"expected")=="expected"
    with pytest.raises(HTTPException) as exc:
        runtime_adapter._epoch_execute(runtime,principal,operation,"wrong",{},"expected")
    assert exc.value.status_code==503


@pytest.mark.parametrize("operation,prefix",[("transition","ART"),("review","ARO"),("handover","ARH")])
def test_epoch_dashboard_capability_is_actor_bound(operation,prefix):
    from app.runtime_config import RuntimeConfig
    from app.commercial_transition_runtime import epoch_write_capability,EPOCH_WRITERS
    from app.ai_api import commercial_session
    import json
    from unittest.mock import patch
    actor,_,_=EPOCH_WRITERS[operation]
    object_id=prefix+"-ABCDEF123456"
    runtime=RuntimeConfig("test","postgresql+psycopg://aranya_lab:fixture@db/aranya_lab",
        True,False,True,"combined_lab",commercial_epoch_read_key="a"*64,
        commercial_epoch_write_fixture=(operation,object_id,"b"*64))
    p=Principal(actor[0],actor[1],Role(actor[2]),3,int(time.time())+120)
    other=Principal("other",actor[1],Role(actor[2]),3,p.session_expires)
    with patch("app.db.RUNTIME",runtime):
        result=json.loads(commercial_session(Response(),p).body)
        assert result["access_profile"]=="EPOCH_SCOPED_WRITE"
        assert result["mutation_enabled"] is True
        assert result["mutation_scope"]=={"operation":operation,"object_id":object_id}
        assert "b"*64 not in json.dumps(result)
        denied=json.loads(commercial_session(Response(),other).body)
        assert denied["access_profile"]=="EPOCH_READ_ONLY" and "mutation_scope" not in denied
