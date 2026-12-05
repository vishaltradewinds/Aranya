"""Offline documentary integrity verifier: standard library only.

A self-consistent packet is not proof of provenance, historic authority,
physical performance, statutory approval, or payable value.
"""
import base64
import hashlib
import json
import math
import re
import sys

MAX_INPUT=12*1024*1024
MAX_OBJECT=1048576
TYPES={"PHOTO","DOCUMENT","NOTE","MEASUREMENT"}

def check(condition):
    if not condition:
        raise ValueError("Invalid documentary packet")

def keys(obj, names):
    check(type(obj) is dict and set(obj)==set(names.split()))

def digest(doc):
    return hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(",",":"),
        ensure_ascii=False,allow_nan=False).encode("utf-8")).hexdigest()

def identifier(v):
    return type(v) is str and 0<len(v)<=100

def sha(v):
    return type(v) is str and re.fullmatch("[0-9a-f]{64}",v) is not None

def note(v):
    return v is None or (type(v) is str and len(v)<=1000)

def verify(packet):
    keys(packet,"version synthetic kind task manifest evidence claim receipt")
    check(type(packet["version"]) is int and packet["version"]==1 and packet["synthetic"] is True)
    task=packet["task"];m=packet["manifest"];evidence=packet["evidence"]
    keys(task,"id journey_id owner_id organization_id stakeholder_id required_types state")
    check(all(identifier(task[k]) for k in ("id","journey_id","owner_id","organization_id")))
    check(task["stakeholder_id"]==task["owner_id"] and task["state"]=="EVIDENCE_PENDING")
    required=task["required_types"]
    check(type(required) is list and len(required)<=30 and all(type(v) is str and v in TYPES for v in required))
    check(type(evidence) is list and 1<=len(evidence)<=8)
    items=[]
    for row in evidence:
        keys(row,"id task_id owner_id organization_id type content_hash payload_b64 registry")
        check(identifier(row["id"]) and row["type"] in TYPES and sha(row["content_hash"]))
        check(row["task_id"]==task["id"] and row["owner_id"]==task["owner_id"] and row["organization_id"]==task["organization_id"])
        b64=row["payload_b64"]
        check(type(b64) is str and len(b64)<=4*((MAX_OBJECT+2)//3))
        payload=base64.b64decode(b64,validate=True)
        check(1<=len(payload)<=MAX_OBJECT and base64.b64encode(payload).decode()==b64)
        check(hashlib.sha256(payload).hexdigest()==row["content_hash"])
        registry=row["registry"]
        keys(registry,"id entity_id captured_by evidence_type content_hash size_bytes storage_status")
        check(registry=={"id":row["id"],"entity_id":task["id"],"captured_by":task["owner_id"],
            "evidence_type":row["type"],"content_hash":row["content_hash"],"size_bytes":len(payload),"storage_status":"DB_STORED"})
        check(type(registry["size_bytes"]) is int)
        items.append({"id":row["id"],"type":row["type"],"sha256":row["content_hash"],"bytes":len(payload)})
    ids=[v["id"] for v in items]
    check(ids==sorted(set(ids)) and set(required)<={v["type"] for v in items})
    rebuilt={"version":2,"task_id":task["id"],"organization_id":task["organization_id"],
        "owner_id":task["owner_id"],"required_types":sorted(set(required)),"items":items}
    # Digest comparison also rejects JSON boolean/number equivalence.
    check(digest(rebuilt)==digest(m))
    claim=packet["claim"];receipt=packet["receipt"]
    if packet["kind"]=="outcome":
        keys(claim,"id task_id outcome_type notes evidence_id state manifest_digest")
        keys(receipt,"outcome_id task_id evidence_id reviewer_id reviewer_org_id authority_ref content_hash outcome_digest note")
        check(identifier(claim["id"]) and identifier(claim["outcome_type"]) and note(claim["notes"]))
        check(claim["state"]=="DOCUMENTED" and claim["task_id"]==task["id"] and claim["evidence_id"]==ids[0])
        check(claim["manifest_digest"]==digest(rebuilt))
        expected=digest({"version":2,"outcome_id":claim["id"],"task_id":task["id"],
            "outcome_type":claim["outcome_type"],"notes":claim["notes"],"manifest_digest":digest(rebuilt)})
        check(receipt["outcome_id"]==claim["id"] and receipt["task_id"]==task["id"] and receipt["evidence_id"]==ids[0])
        check(receipt["content_hash"]==items[0]["sha256"] and receipt["outcome_digest"]==expected)
        check(identifier(receipt["reviewer_id"]) and identifier(receipt["reviewer_org_id"]))
        check(receipt["reviewer_id"]!=task["owner_id"] and receipt["reviewer_org_id"]!=task["organization_id"])
        check(type(receipt["authority_ref"]) is str and 0<len(receipt["authority_ref"].strip())<=500)
        check(note(receipt["note"]) and type(receipt["note"]) is str and bool(receipt["note"].strip()))
    elif packet["kind"]=="handover":
        keys(claim,"id task_id sender_id recipient_id organization_id journey_id evidence_id quantity unit notes state accepted_by packet packet_digest")
        keys(receipt,"handover_id recipient_id packet_digest note")
        check(identifier(claim["id"]) and identifier(claim["recipient_id"]) and note(claim["notes"]))
        check(claim["state"]=="ACCEPTED" and claim["task_id"]==task["id"] and claim["evidence_id"]==ids[0])
        check(claim["sender_id"]==task["owner_id"] and claim["recipient_id"]!=task["owner_id"])
        check(claim["organization_id"]==task["organization_id"] and claim["journey_id"]==task["journey_id"])
        check(claim["accepted_by"]==claim["recipient_id"])
        q=claim["quantity"]
        check(q is None or (type(q) in (int,float) and math.isfinite(q) and q>0))
        check(claim["unit"] is None or (type(claim["unit"]) is str and len(claim["unit"])<=30))
        expected_packet={"version":1,"handover_id":claim["id"],"task_id":task["id"],
            "journey_id":task["journey_id"],"organization_id":task["organization_id"],
            "sender_id":claim["sender_id"],"recipient_id":claim["recipient_id"],
            "quantity":q,"unit":claim["unit"],"notes":claim["notes"],"evidence":rebuilt}
        expected=digest(expected_packet)
        check(digest(claim["packet"])==expected and claim["packet_digest"]==expected)
        check(receipt["handover_id"]==claim["id"] and receipt["recipient_id"]==claim["recipient_id"]
              and receipt["packet_digest"]==expected and note(receipt["note"]))
    else:
        raise ValueError("Unsupported documentary packet")
    return {"state":"DOCUMENTARY_INTEGRITY_MATCH","kind":packet["kind"],
        "subject_id":claim["id"],"evidence_count":len(items),"binding_digest":expected,
        "snapshot_digest":digest(packet),"provenance_verified":False,"historical_authority_verified":False,
        "physical_outcome_verified":False,"payable":False,"production_authorized":False}

def unique_pairs(pairs):
    obj={}
    for key,value in pairs:
        check(key not in obj)
        obj[key]=value
    return obj

def main():
    try:
        raw=sys.stdin.buffer.read(MAX_INPUT+1)
        check(0<len(raw)<=MAX_INPUT)
        packet=json.loads(raw,object_pairs_hook=unique_pairs,parse_constant=lambda _:check(False))
        result=verify(packet)
        print(json.dumps(result,sort_keys=True))
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
