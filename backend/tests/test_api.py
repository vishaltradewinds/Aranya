import os
# Isolated test signing material, not a deployment credential.
os.environ.setdefault("ARANYA_JWT_SECRET","synthetic-api-test-signing-key-0123456789")
from fastapi.testclient import TestClient
from app.main import app
from app.auth import Principal,Role,issue_token
import pytest
from datetime import datetime, timezone
from app.db import Base, engine, SessionLocal, OrganizationRecord, UserRecord, CommercialLotReviewGrant

@pytest.fixture(scope="module", autouse=True)
def current_identity_fixture():
    assert engine.dialect.name == "sqlite", "API fixture must never bootstrap a managed database"
    Base.metadata.create_all(engine)
    now=datetime.now(timezone.utc)
    with SessionLocal() as db:
        for user,org,role in [("producer-001","org-001","PRODUCER"),("reviewer-001","org-compliance","COMPLIANCE")]:
            if db.get(OrganizationRecord,org) is None:
                db.add(OrganizationRecord(id=org,name=org,org_type="COMMERCIAL",created_at=now))
                db.flush()
            if db.get(UserRecord,user) is None:
                db.add(UserRecord(id=user,organization_id=org,name=user,role=role,active=True,created_at=now))
        db.commit()

client=TestClient(app)
def auth(role=Role.PRODUCER,user="producer-001",org="org-001"):
    return {"Authorization":f"Bearer {issue_token(Principal(user,org,role))}"}
def test_health():
    response=client.get("/health"); assert response.status_code==200
def test_auth_required():
    response=client.post("/api/v1/lots",json={"producer_id":"producer-001","product":"bamboo","quantity_kg":500,"origin_state":"Madhya Pradesh","origin_district":"Jabalpur","source_type":"DECLARED"})
    assert response.status_code==401
def test_lot_starts_unknown_and_audited():
    response=client.post("/api/v1/lots",headers=auth(),json={"producer_id":"producer-001","product":"bamboo","species":"Bambusa bambos","quantity_kg":500,"origin_state":"Madhya Pradesh","origin_district":"Jabalpur","source_type":"DECLARED"})
    assert response.status_code==201
    lot=response.json(); assert lot["regulatory_status"]=="UNKNOWN"; assert lot["status"]=="ELIGIBILITY_REVIEW"
    audit_response=client.get(f"/api/v1/audit/{lot['id']}",headers=auth())
    assert audit_response.status_code==200
    assert len(audit_response.json())==1

def test_evidence_chain_is_append_only_and_verifiable():
    response=client.post("/api/v1/lots",headers=auth(),json={"producer_id":"producer-001","product":"bamboo","species":"Bambusa bambos","quantity_kg":100,"origin_state":"Madhya Pradesh","origin_district":"Jabalpur","source_type":"DECLARED"})
    assert response.status_code==201
    lot=response.json()
    lot_id=lot["id"]
    evidence=client.post(f"/api/v1/lots/{lot_id}/evidence",headers=auth(),json={"evidence_type":"ORIGIN","source":"producer-declaration","reference":"doc://origin-001","metadata":{"note":"initial"}})
    assert evidence.status_code==201
    first=evidence.json()
    with SessionLocal() as db:
        db.add(CommercialLotReviewGrant(lot_id=lot_id,reviewer_id="reviewer-001",
            reviewer_org_id="org-compliance",active=True,authority_ref="synthetic-independent-review"))
        db.commit()
    verify=client.post(f'/api/v1/evidence/{first["id"]}/verify',headers=auth(Role.COMPLIANCE,user="reviewer-001",org="org-compliance"),json={"status":"DOCUMENTED","verifier_note":"document checked"})
    assert verify.status_code==200
    second=verify.json()
    assert second["id"] != first["id"]
    listed=client.get(f"/api/v1/lots/{lot_id}/evidence",headers=auth())
    assert listed.status_code==200
    records=listed.json()
    assert len(records)==2
    assert records[0]["status"]=="CLAIMED"
    assert records[1]["status"]=="DOCUMENTED"


def test_lifespan_requires_managed_database_readiness(monkeypatch):
    from types import SimpleNamespace
    from app import main
    calls=[]
    monkeypatch.setattr(main,'RUNTIME',SimpleNamespace(environment='staging',requires_migrations=True,managed=True))
    monkeypatch.setattr(main,'init_db',lambda:calls.append('init'))
    def verify(engine,*,managed,require_restricted_role):
        assert engine is main.engine
        assert managed is True and require_restricted_role is True
        calls.append('readiness')
    monkeypatch.setattr(main,'check_database',verify)
    with TestClient(main.app) as scoped:
        assert calls==['init','readiness']
        assert scoped.get('/health/live').status_code==200


def test_lifespan_refuses_failed_database_readiness(monkeypatch):
    import pytest
    from types import SimpleNamespace
    from app import main
    monkeypatch.setattr(main,'RUNTIME',SimpleNamespace(environment='staging',requires_migrations=True,managed=True))
    monkeypatch.setattr(main,'init_db',lambda:None)
    def refuse(*args,**kwargs):
        raise RuntimeError('Synthetic readiness failure')
    monkeypatch.setattr(main,'check_database',refuse)
    with pytest.raises(RuntimeError,match='Synthetic readiness failure'):
        with TestClient(main.app):
            pytest.fail('Application served before readiness')


def test_production_lifespan_blocks_before_database_access(monkeypatch):
    import pytest
    from types import SimpleNamespace
    from app import main
    monkeypatch.setattr(main,'RUNTIME',SimpleNamespace(environment='production',requires_migrations=True,managed=True))
    monkeypatch.setattr(main,'init_db',lambda:pytest.fail('Database initialization attempted'))
    monkeypatch.setattr(main,'check_database',lambda *a,**k:pytest.fail('Database readiness attempted'))
    with pytest.raises(RuntimeError,match='Production release HOLD'):
        with TestClient(main.app):
            pytest.fail('Production served during HOLD')
    assert TestClient(main.app).get('/health/ready').status_code==503
