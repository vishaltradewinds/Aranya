"""Commit a synthetic measured handover through actual restricted acknowledgement.

Export only the exact committed packet and a separately assembled fixture
criterion. No permanent schema, real instrument or calibration assertion.
"""
import json
from secrets import token_hex
import httpx
from sqlalchemy import create_engine,text
from sqlalchemy.pool import NullPool
from .auth import Principal,Role,issue_token
from .db_security_probe import identity,require,scalar
from .schema_readiness import check_runtime_role
from .commercial_handover_write_probe import RECIPIENT,ROLES,CALL,setup,cleanup,inspect_definer
from .commercial_verifier_snapshot import snapshot
from .commercial_verify_worker import digest
from .commercial_field_criteria import CONTRACT,MEASUREMENT

def prepare(source_signer=None):
    token=issue_token(Principal("commercial-native-owner","commercial-native-a",Role.PRODUCER),expires_minutes=5)
    with httpx.Client(base_url="http://127.0.0.1:8000/api/v1/",timeout=15,trust_env=False,
                      headers={"Authorization":"Bearer "+token}) as client:
        def post(path,code,body):
            r=client.post(path,json=body)
            require(r.status_code==code,"Measurement fixture HTTP setup failed")
            return r.json()
        j=post("journeys",201,{"message":"I have 2 kg bamboo"})["id"]
        post("journeys/"+j+"/advance",200,{"state":"INTENT_CONFIRMED","next_action":"ignored"})
        t=post("work/tasks",201,{"journey_id":j,"task_type":"SERVICE","title":"Synthetic measured handover",
            "evidence_required":["MEASUREMENT"]})["id"]
        path="work/tasks/"+t
        for state in ("ACCEPTED","IN_PROGRESS"):
            post(path+"/state",200,{"state":state})
        measurement={"contract":MEASUREMENT,"synthetic":True,"task_id":t,"organization_id":"commercial-native-a",
            "observer_id":"fixture-observer","observer_org_id":"fixture-external-org","instrument_id":"fixture-scale",
            "calibration_ref":"SYNTHETIC-fixture-cal","observed_at":150,"unit":"kg","quality":"SIMULATED_OK",
            "gross_kg":"3.000","tare_kg":"1.000","gross_uncertainty_kg":"0.010","tare_uncertainty_kg":"0.010"}
        raw=json.dumps(measurement,sort_keys=True,separators=(",",":")).encode()
        if source_signer is not None:
            source_signer(raw)
        r=client.post(path+"/evidence",params={"evidence_type":"MEASUREMENT"},
            files={"file":("measurement.json",raw,"application/octet-stream")})
        require(r.status_code==201,"Measurement capture failed")
        eid=r.json()["id"]
        proposal=post("transactions/tasks/"+t+"/handover",201,{"to_party":"commercial-native-receiver",
            "evidence_ids":[eid],"quantity":2,"unit":"kg","notes":"synthetic measurement terms"})
        return t,eid,proposal

def run(owner,source_signer=None):
    task,eid,proposal=prepare(source_signer)
    passwords={role:token_hex(32) for role in ROLES}
    setup(owner,passwords)
    writer=None
    try:
        inspect_definer(owner)
        writer=create_engine(owner.url.set(username=RECIPIENT,password=passwords[RECIPIENT]),
            poolclass=NullPool,hide_parameters=True)
        with writer.begin() as c:
            check_runtime_role(c)
            require(tuple(c.execute(text("SELECT current_database(),session_user,current_user")).one())==
                ("aranya_lab",RECIPIENT,RECIPIENT),"Wrong restricted recipient")
            require(c.execute(CALL,{"handover":proposal["id"],"digest":proposal["packet_digest"],
                "note":"synthetic measured receipt"}).scalar_one()=="ACCEPTED","Restricted acknowledgement failed")
    finally:
        if writer is not None:
            writer.dispose()
        cleanup(owner)
    with owner.connect().execution_options(isolation_level="REPEATABLE READ") as c:
        with c.begin():
            c.exec_driver_sql("SET TRANSACTION READ ONLY")
            identity(c)
            packet=snapshot(c,"handover",proposal["id"])
            require(scalar(c,"SELECT count(*) FROM public.settlements WHERE task_id=:t",{"t":task})==0,
                "Unexpected settlement")
    criterion={"contract":CONTRACT,"synthetic":True,"criterion_id":"fixture-mass","version":1,
        "reference":"SYNTHETIC-fixture-criteria","subject_id":proposal["id"],"task_id":task,
        "organization_id":"commercial-native-a","binding_digest":proposal["packet_digest"],
        "snapshot_digest":digest(packet),"measurement_id":eid,"observer_id":"fixture-observer",
        "observer_org_id":"fixture-external-org","instrument_id":"fixture-scale","calibration_ref":"SYNTHETIC-fixture-cal",
        "window_start":100,"window_end":200,"minimum_kg":"1.950","maximum_kg":"2.050","max_uncertainty_kg":"0.030"}
    return {"packet":packet,"criterion":criterion,"expected_criteria_digest":digest(criterion)}

def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
        and engine.dialect.name=="postgresql","Disposable native lab required")
    check_database(engine,managed=True)
    print(json.dumps(run(engine),ensure_ascii=False,allow_nan=False))

if __name__=="__main__":
    main()
