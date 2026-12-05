import base64
import copy
import hashlib
import pytest
from app.commercial_verify_worker import verify,digest,unique_pairs

def packet(kind):
    raw=b"synthetic measurement"
    h=hashlib.sha256(raw).hexdigest()
    t={"id":"t","journey_id":"j","owner_id":"owner","organization_id":"a",
       "stakeholder_id":"owner","required_types":["DOCUMENT"],"state":"EVIDENCE_PENDING"}
    e={"id":"e","task_id":"t","owner_id":"owner","organization_id":"a","type":"DOCUMENT",
       "content_hash":h,"payload_b64":base64.b64encode(raw).decode(),
       "registry":{"id":"e","entity_id":"t","captured_by":"owner","evidence_type":"DOCUMENT",
                   "content_hash":h,"size_bytes":len(raw),"storage_status":"DB_STORED"}}
    m={"version":2,"task_id":"t","organization_id":"a","owner_id":"owner",
       "required_types":["DOCUMENT"],"items":[{"id":"e","type":"DOCUMENT","sha256":h,"bytes":len(raw)}]}
    if kind=="outcome":
        c={"id":"o","task_id":"t","outcome_type":"SERVICE","notes":"claim","evidence_id":"e",
           "state":"DOCUMENTED","manifest_digest":digest(m)}
        r={"outcome_id":"o","task_id":"t","evidence_id":"e","reviewer_id":"reviewer","reviewer_org_id":"b",
           "authority_ref":"fixture","content_hash":h,"note":"document checked",
           "outcome_digest":digest({"version":2,"outcome_id":"o","task_id":"t","outcome_type":"SERVICE",
                                    "notes":"claim","manifest_digest":digest(m)})}
    else:
        p={"version":1,"handover_id":"h","task_id":"t","journey_id":"j","organization_id":"a",
           "sender_id":"owner","recipient_id":"receiver","quantity":2.0,"unit":"kg","notes":"terms","evidence":m}
        c={"id":"h","task_id":"t","sender_id":"owner","recipient_id":"receiver","organization_id":"a",
           "journey_id":"j","evidence_id":"e","quantity":2.0,"unit":"kg","notes":"terms","state":"ACCEPTED",
           "accepted_by":"receiver","packet":p,"packet_digest":digest(p)}
        r={"handover_id":"h","recipient_id":"receiver","packet_digest":digest(p),"note":"received"}
    return {"version":1,"synthetic":True,"kind":kind,"task":t,"manifest":m,"evidence":[e],"claim":c,"receipt":r}

@pytest.mark.parametrize("kind",["outcome","handover"])
def test_integrity_worker_only_reports_documentary_match(kind):
    report=verify(packet(kind))
    assert report["state"]=="DOCUMENTARY_INTEGRITY_MATCH"
    assert not any(report[k] for k in ("provenance_verified","historical_authority_verified",
        "physical_outcome_verified","payable","production_authorized"))

@pytest.mark.parametrize("kind",["outcome","handover"])
@pytest.mark.parametrize("mutation",[
    lambda p:p.update(synthetic=False),
    lambda p:p["evidence"][0].update(payload_b64="YWJj"),
    lambda p:p["evidence"][0]["registry"].update(size_bytes=0),
    lambda p:p["evidence"][0].update(organization_id="foreign"),
    lambda p:p["manifest"].update(required_types=[]),
    lambda p:p["task"].update(required_types=["PHOTO"]),
    lambda p:p["evidence"].append(copy.deepcopy(p["evidence"][0])),
    lambda p:p["claim"].update(notes="modified"),
    lambda p:p["task"].update(state="COMPLETED"),
    lambda p:p["receipt"].update(**{("outcome_digest" if p["kind"]=="outcome" else "packet_digest"):"0"*64}),
])
def test_worker_rejects_substitution(kind,mutation):
    p=packet(kind);mutation(p)
    with pytest.raises(ValueError):
        verify(p)

def test_worker_rejects_duplicate_json_keys():
    with pytest.raises(ValueError):
        unique_pairs([("kind","outcome"),("kind","handover")])
