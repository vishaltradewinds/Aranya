"""PC-02.4B.2: real HTTP and PostgreSQL 16 commercial evidence acceptance.

Only the disposable combined simulation lab; fixture grants are not production
authority. Run after the existing recovery and department acceptance probes.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from uuid import uuid4
import json

import httpx
from sqlalchemy import text

from .auth import Principal, Role, issue_token
from .db_security_probe import identity, require, scalar, expect_sqlstate
from .commercial_task_evidence import canonical_digest, claim_digest


def main():
    from .db import engine, RUNTIME, SessionLocal, WorkOutcomeRecord, WorkTaskRecord
    from .db import CommercialTaskEvidence, CommercialOutcomeManifest
    from .schema_readiness import check_database

    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment == "test"
            and engine.dialect.name == "postgresql", "Disposable commercial lab required")
    check_database(engine, managed=True)
    org_a, org_b = "commercial-native-a", "commercial-native-b"
    roles = {"owner": (org_a, Role.PRODUCER), "receiver": (org_a, Role.PRODUCER),
             "foreign": (org_b, Role.PRODUCER), "admin": (org_b, Role.ADMIN),
             "reviewer": (org_b, Role.COMPLIANCE),
             "same": (org_a, Role.COMPLIANCE)}
    users = {name: "commercial-native-" + name for name in roles}
    with engine.begin() as c:
        identity(c)
        require(scalar(c, "SELECT count(*) FROM organizations WHERE id IN (:a,:b)",
                       {"a": org_a, "b": org_b}) == 0, "Commercial fixture already exists")
        for org in (org_a, org_b):
            c.execute(text("INSERT INTO organizations(id,name,org_type,created_at) "
                           "VALUES (:org,:org,'COMMERCIAL',now())"), {"org": org})
        for name, (org, role) in roles.items():
            c.execute(text("INSERT INTO users(id,organization_id,name,role,active,created_at) "
                           "VALUES (:u,:org,:u,:role,true,now())"),
                      {"u": users[name], "org": org, "role": role.value})
    tokens = {name: issue_token(Principal(users[name], org, role), expires_minutes=10)
              for name, (org, role) in roles.items()}
    base = "http://127.0.0.1:8000/api/v1"
    checks = 0

    def request(actor, method, path, **kwargs):
        with httpx.Client(timeout=15, trust_env=False, follow_redirects=False) as client:
            return client.request(method, base + path,
                                  headers={"Authorization": "Bearer " + tokens[actor]}, **kwargs)

    def call(actor, method, path, want, **kwargs):
        nonlocal checks
        response = request(actor, method, path, **kwargs)
        require(response.status_code == want,
                f"Commercial {method} {path} expected {want}, got {response.status_code}")
        checks += 1
        return response

    def post(actor, path, want, **body):
        return call(actor, "POST", path, want, json=body).json()

    def task(journey, required):
        result = post("owner", "/work/tasks", 201, journey_id=journey, task_type="SERVICE",
                      title="Synthetic native evidence exercise", evidence_required=required)
        path = "/work/tasks/" + result["id"]
        for state in ("ACCEPTED", "IN_PROGRESS"):
            post("owner", path + "/state", 200, state=state)
        return result["id"], path

    def capture(path, kind, payload):
        result = call("owner", "POST", path + "/evidence", 201, params={"evidence_type": kind},
                      files={"file": ("fixture.bin", payload, "application/octet-stream")}).json()
        require(result["storage_status"] == "DB_STORED", "Evidence not durably bound")
        return result["id"]

    def grant(task_id, actor):
        with engine.begin() as c:
            identity(c)
            c.execute(text("INSERT INTO commercial_task_review_grants "
                           "(task_id,reviewer_id,reviewer_org_id,active,authority_ref) "
                           "VALUES (:t,:u,:org,true,'synthetic native grant')"),
                      {"t": task_id, "u": users[actor], "org": roles[actor][0]})

    def active(table, actor, value, task_id=None):
        with engine.begin() as c:
            identity(c)
            if table == "users":
                stmt = "UPDATE users SET active=:v WHERE id=:u"
            elif table == "commercial_task_review_grants":
                stmt = "UPDATE commercial_task_review_grants SET active=:v WHERE reviewer_id=:u AND task_id=:t"
            else:
                raise RuntimeError("Invalid fixture table")
            result = c.execute(text(stmt), {"u": users[actor], "v": value, "t": task_id})
            require(result.rowcount == 1, "Fixture revocation did not affect exact actor")

    j = post("owner", "/journeys", 201, message="I have 2 kg bamboo")["id"]
    post("owner", "/journeys/" + j + "/advance", 200, state="INTENT_CONFIRMED", next_action="ignored")
    t, path = task(j, ["PHOTO", "DOCUMENT"])
    _, other_path = task(j, ["DOCUMENT"])
    photo = capture(path, "PHOTO", b"synthetic photo")
    document = capture(path, "DOCUMENT", b"synthetic document")
    other = capture(other_path, "DOCUMENT", b"unrelated document")
    outcome_path = path + "/outcomes"
    for ids in ([photo], [photo, photo], [photo, other], []):
        post("owner", outcome_path, 409, outcome_type="SERVICE", evidence_ids=ids)
    for actor in ("foreign", "admin"):
        call(actor, "GET", path, 404)
        post(actor, outcome_path, 404, outcome_type="SERVICE", evidence_ids=[photo, document])
        call(actor, "GET", path + "/evidence/" + photo, 404)
    claim = post("owner", outcome_path, 201, outcome_type="SERVICE", evidence_ids=[document, photo])
    oid = claim["id"]
    review_path = outcome_path + "/" + oid + "/review"
    download = path + "/evidence/" + document
    call("reviewer", "GET", review_path, 404)
    grant(t, "reviewer")
    grant(t, "same")
    call("same", "GET", review_path, 404)
    packet = call("reviewer", "GET", review_path, 200).json()
    manifest = packet["manifest"]
    require(manifest["version"] == 2 and manifest["required_types"] == ["DOCUMENT", "PHOTO"]
            and [i["id"] for i in manifest["items"]] == sorted([photo, document])
            and canonical_digest(manifest) == claim["manifest_digest"] == packet["manifest_digest"],
            "Canonical manifest mismatch")
    evidence = call("reviewer", "GET", download, 200)
    require(evidence.content == b"synthetic document" and evidence.headers.get("cache-control") == "no-store",
            "Evidence retrieval mismatch")
    body = {"note": "Synthetic documentary check", "expected_digest": packet["expected_digest"]}
    active("commercial_task_review_grants", "reviewer", False, t)
    call("reviewer", "GET", download, 404)
    post("reviewer", review_path, 404, **body)
    active("commercial_task_review_grants", "reviewer", True, t)
    active("users", "reviewer", False)
    post("reviewer", review_path, 403, **body)
    active("users", "reviewer", True)
    post("reviewer", review_path, 409, **{**body, "expected_digest": "0" * 64})

    # Modify only the secondary registry fixture (never the immutable payload).
    # Restore it even if the denial assertion fails.
    secondary = sorted([photo, document])[1]
    with engine.begin() as c:
        identity(c)
        old = scalar(c, "SELECT content_hash FROM evidence_objects WHERE id=:id", {"id": secondary})
        c.execute(text("UPDATE evidence_objects SET content_hash=:hash WHERE id=:id"),
                  {"hash": "0" * 64, "id": secondary})
    try:
        post("reviewer", review_path, 409, **body)
    finally:
        with engine.begin() as c:
            identity(c)
            c.execute(text("UPDATE evidence_objects SET content_hash=:hash WHERE id=:id"),
                      {"hash": old, "id": secondary})

    # Separate HTTP requests and independent database sessions race on the task.
    barrier = Barrier(2, timeout=5)
    def submit():
        barrier.wait()
        return request("reviewer", "POST", review_path, json=body)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        responses = [f.result(timeout=25) for f in futures]
    require(sorted(r.status_code for r in responses) == [201, 409],
            "Concurrent review did not commit exactly once")
    receipt = next(r.json() for r in responses if r.status_code == 201)
    require(receipt["outcome_digest"] == packet["expected_digest"]
            and receipt["physical_outcome_verified"] is False and receipt["payable"] is False,
            "Documentary receipt exceeded authority")
    post("reviewer", review_path, 409, **body)
    require(call("owner", "GET", path, 200).json()["state"] == "EVIDENCE_PENDING",
            "Documentary review improperly completed work")
    post("owner", "/transactions/tasks/" + t + "/settlements", 409,
         payer=users["receiver"], payee=users["owner"], amount=100, basis="synthetic fixture",
         outcome_id=oid)

    # Explicitly construct a historical v1 record without a manifest. This is
    # compatibility of the old record shape, not a populated migration replay.
    legacy_task, legacy_path = task(j, ["PHOTO"])
    legacy_eid = capture(legacy_path, "PHOTO", b"historical fixture")
    legacy_oid = "legacy-" + uuid4().hex
    with SessionLocal() as s:
        legacy = WorkOutcomeRecord(id=legacy_oid, task_id=legacy_task, outcome_type="SERVICE",
                                   state="CLAIMED", evidence_id=legacy_eid, notes="v1 fixture",
                                   created_at=datetime.now(timezone.utc))
        s.add(legacy)
        s.get(WorkTaskRecord, legacy_task).state = "EVIDENCE_PENDING"
        s.flush()
        legacy_digest = claim_digest(legacy, s.get(CommercialTaskEvidence, legacy_eid))
        require(s.get(CommercialOutcomeManifest, legacy_oid) is None, "Historical fixture has manifest")
        s.commit()
    grant(legacy_task, "reviewer")
    legacy_review = legacy_path + "/outcomes/" + legacy_oid + "/review"
    legacy_packet = call("reviewer", "GET", legacy_review, 200).json()
    require(legacy_packet["manifest"] is None and legacy_packet["expected_digest"] == legacy_digest,
            "Historical digest compatibility failed")
    post("reviewer", legacy_review, 201, note="Historical fixture reviewed", expected_digest=legacy_digest)

    # Migration-installed guards must reject even the disposable lab owner.
    with engine.begin() as c:
        identity(c)
        require(scalar(c, "SELECT count(*) FROM commercial_outcome_reviews WHERE outcome_id=:id",
                       {"id": oid}) == 1, "Duplicate or missing review receipt")
        require(scalar(c, "SELECT outcome_digest FROM commercial_outcome_reviews WHERE outcome_id=:id",
                       {"id": oid}) == packet["expected_digest"], "Persisted digest mismatch")
        for table, column in (("commercial_task_evidence", "content_hash"),
                              ("commercial_outcome_reviews", "outcome_digest"),
                              ("commercial_outcome_manifests", "manifest_digest")):
            expect_sqlstate(c, f"UPDATE public.{table} SET {column}={column}", "23514")
            expect_sqlstate(c, f"DELETE FROM public.{table}", "23514")
        # Revision 0031 adds a referencing canonical linkage table. PostgreSQL
        # rejects incomplete truncate sets before firing statement triggers.
        expect_sqlstate(c, "TRUNCATE public.commercial_outcome_reviews", "0A000")
        expect_sqlstate(c, "TRUNCATE public.commercial_task_evidence,public.commercial_outcome_reviews", "0A000")
        # Complete dependency sets must still trigger the immutable guards.
        for statement in ("TRUNCATE public.commercial_outcome_manifests",
                          "TRUNCATE public.commercial_outcome_reviews,public.commercial_review_grant_documentary_links",
                          "TRUNCATE public.commercial_task_evidence,public.commercial_outcome_reviews,public.commercial_review_grant_documentary_links"):
            expect_sqlstate(c, statement, "23514")
        require(scalar(c, "SELECT count(*) FROM commercial_outcome_manifests WHERE outcome_id=:id",
                       {"id": oid}) == 1, "Manifest lost after denied mutation")
    print(json.dumps({"commercial_http_checks": checks + 2, "concurrent_review_statuses": [201, 409],
                      "immutable_sql_denials": 11, "historical_record_compatible": True,
                      "production_roles_qualified": False, "production_authorized": False}, sort_keys=True))


if __name__ == "__main__":
    main()
