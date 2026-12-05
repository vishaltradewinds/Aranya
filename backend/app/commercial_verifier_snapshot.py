"""Read-only, owner-trusted synthetic snapshot export for offline verification.

This is not an externally authorized evidence-disclosure API. Each packet uses
one repeatable-read database snapshot. No identity credentials leave the lab.
"""
import base64
import json
from sqlalchemy import text
from .db_security_probe import identity,require

def row(c,sql,**params):
    return dict(c.execute(text(sql),params).mappings().one())

def snapshot(c,kind,subject,*,read_schema="public"):
    require(read_schema=="public" or (read_schema=="aranya_probe_source_read" and kind=="handover"),
            "Unsupported snapshot read scope")
    def read(sql,**params):
        return row(c,sql.replace("public.",read_schema+"."),**params)
    if kind=="outcome":
        claim=read("SELECT id,task_id,outcome_type,notes,evidence_id,state FROM public.work_outcomes WHERE id=:id",id=subject)
        m=read("SELECT manifest,manifest_digest FROM public.commercial_outcome_manifests WHERE outcome_id=:id AND task_id=:t",id=subject,t=claim["task_id"])
        manifest=m["manifest"];claim["manifest_digest"]=m["manifest_digest"]
        receipt=read("SELECT outcome_id,task_id,evidence_id,reviewer_id,reviewer_org_id,authority_ref,content_hash,outcome_digest,note FROM public.commercial_outcome_reviews WHERE outcome_id=:id",id=subject)
    elif kind=="handover":
        claim=read("""SELECT h.id,h.task_id,h.from_party AS sender_id,h.to_party AS recipient_id,
            s.organization_id,s.journey_id,h.evidence_id,h.quantity,h.unit,h.notes,h.state,h.accepted_by,
            p.packet,p.packet_digest FROM public.handovers h JOIN public.commercial_handover_scope s
            ON s.handover_id=h.id AND s.task_id=h.task_id AND s.sender_id=h.from_party AND s.recipient_id=h.to_party
            JOIN public.commercial_handover_packets p ON p.handover_id=h.id WHERE h.id=:id""",id=subject)
        manifest=claim["packet"]["evidence"]
        receipt=read("SELECT handover_id,recipient_id,packet_digest,note FROM public.commercial_handover_acknowledgements WHERE handover_id=:id",id=subject)
    else:
        raise ValueError("Unsupported snapshot kind")
    task=read("""SELECT t.id,t.journey_id,s.owner_id,s.organization_id,j.stakeholder_id,
        t.evidence_required AS required_types,t.state FROM public.work_tasks t
        JOIN public.journeys j ON j.id=t.journey_id JOIN public.commercial_journey_scope s
        ON s.journey_id=j.id WHERE t.id=:id""",id=claim["task_id"])
    require(task["organization_id"]=="commercial-native-a" and task["owner_id"]=="commercial-native-owner","Synthetic scope required")
    ids=[item["id"] for item in manifest["items"]]
    require(1<=len(ids)<=8 and ids==sorted(set(ids)),"Invalid snapshot manifest")
    evidence=[]
    for eid in ids:
        e=read("""SELECT evidence_id AS id,task_id,owner_id,organization_id,evidence_type AS type,
            content_hash,payload FROM public.commercial_task_evidence WHERE evidence_id=:id AND task_id=:t""",id=eid,t=task["id"])
        payload=e.pop("payload")
        require(1<=len(payload)<=1048576,"Invalid snapshot payload")
        e["payload_b64"]=base64.b64encode(payload).decode("ascii")
        e["registry"]=read("SELECT id,entity_id,captured_by,evidence_type,content_hash,size_bytes,storage_status FROM public.evidence_objects WHERE id=:id",id=eid)
        evidence.append(e)
    return {"version":1,"synthetic":True,"kind":kind,"task":task,"manifest":manifest,
            "evidence":evidence,"claim":claim,"receipt":receipt}

def committed_packets(engine):
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
        with c.begin():
            c.exec_driver_sql("SET TRANSACTION READ ONLY")
            identity(c)
            outcome=c.execute(text("""SELECT r.outcome_id FROM public.commercial_outcome_reviews r
                JOIN public.commercial_outcome_manifests m ON m.outcome_id=r.outcome_id
                WHERE r.reviewer_id='commercial-native-reviewer' ORDER BY r.recorded_at DESC,r.outcome_id LIMIT 1""")).scalar_one()
            handover=c.execute(text("""SELECT a.handover_id FROM public.commercial_handover_acknowledgements a
                WHERE a.recipient_id='commercial-native-receiver' ORDER BY a.recorded_at DESC,a.handover_id LIMIT 1""")).scalar_one()
            return [snapshot(c,"outcome",outcome),snapshot(c,"handover",handover)]

def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and engine.dialect.name=="postgresql","Disposable native lab required")
    print(json.dumps(committed_packets(engine),ensure_ascii=False,allow_nan=False))

if __name__=="__main__":
    main()
