"""Canonical packet binds proposal terms and exact evidence, not payable value."""
from fastapi import HTTPException
from .db import CommercialHandoverPacket
from .commercial_task_evidence import build_manifest, canonical_digest

def make_packet(h,task,manifest,organization_id):
    return {"version":1,"handover_id":h.id,"task_id":task.id,"journey_id":task.journey_id,
            "organization_id":organization_id,"sender_id":h.from_party,"recipient_id":h.to_party,
            "quantity":h.quantity,"unit":h.unit,"notes":h.notes,"evidence":manifest}

def validated_packet(db,h,task,organization_id):
    row=db.get(CommercialHandoverPacket,h.id)
    if row is None:
        return None
    try:
        ids=[item["id"] for item in row.packet["evidence"]["items"]]
        if not all(isinstance(eid,str) for eid in ids):
            raise ValueError("Invalid IDs")
    except (KeyError,TypeError,ValueError):
        raise HTTPException(409,"Handover packet invalid") from None
    manifest=build_manifest(db,task,ids,h.from_party,organization_id)
    rebuilt=make_packet(h,task,manifest,organization_id)
    if (h.evidence_id!=manifest["items"][0]["id"] or rebuilt!=row.packet
        or canonical_digest(rebuilt)!=row.packet_digest):
        raise HTTPException(409,"Handover packet changed")
    return row
