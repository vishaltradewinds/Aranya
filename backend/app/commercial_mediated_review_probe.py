"""Real HTTP documentary receipt mediation against a temporary exact packet.

Only the integrated synthetic lab. The owner remains the trusted assembler;
the restricted reviewer connection performs the receipt mutation.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from secrets import token_hex
from time import monotonic,sleep
import json
import os
import subprocess
import sys
import httpx
from sqlalchemy import text
from .auth import Principal,Role,issue_token
from .db_security_probe import identity,require,scalar
from .commercial_review_write_probe import REVIEWER,SAME,ROLES,FN,prepare,setup,cleanup,inspect_definer

def run(owner):
    packet=prepare(owner)
    passwords={role:token_hex(32) for role in ROLES}
    setup(owner,passwords,packet)
    server=None
    checks=0
    try:
        definer_checks=inspect_definer(owner)
        env={**os.environ,"ARANYA_LAB_REVIEW_MEDIATION":"true",
             "ARANYA_LAB_REVIEW_WRITER_B":passwords[REVIEWER],
             "ARANYA_LAB_REVIEW_WRITER_A":passwords[SAME]}
        server=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app",
            "--host","127.0.0.1","--port","8001","--no-access-log"],env=env,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        base="http://127.0.0.1:8001"
        with httpx.Client(timeout=3,trust_env=False) as client:
            deadline=monotonic()+25
            while monotonic()<deadline and server.poll() is None:
                try:
                    if client.get(base+"/health/ready").status_code==200:
                        break
                except httpx.HTTPError:
                    pass
                sleep(.3)
            else:
                raise RuntimeError("Restricted review API did not become ready")
        tokens={
            "reviewer":issue_token(Principal("commercial-native-reviewer","commercial-native-b",Role.COMPLIANCE),expires_minutes=5),
            "same":issue_token(Principal("commercial-native-same","commercial-native-a",Role.COMPLIANCE),expires_minutes=5),
            "owner":issue_token(Principal("commercial-native-owner","commercial-native-a",Role.PRODUCER),expires_minutes=5),
        }
        path="/api/v1/work/tasks/"+packet["task_id"]+"/outcomes/"+packet["outcome_id"]+"/review"
        body={"note":"synthetic documentary review","expected_digest":packet["outcome_digest"]}
        def request(actor,method="POST",data=None,route=None):
            with httpx.Client(timeout=20,trust_env=False,follow_redirects=False) as client:
                return client.request(method,base+(route or path),json=data,
                    headers={"Authorization":"Bearer "+tokens[actor]})
        def check(actor,code,method="POST",data=None,route=None):
            nonlocal checks
            r=request(actor,method,data,route)
            require(r.status_code==code,f"Restricted review HTTP expected {code}, got {r.status_code}")
            checks+=1
            return r
        def unchanged():
            nonlocal checks
            with owner.connect() as c:
                identity(c)
                require(scalar(c,"SELECT state FROM public.work_outcomes WHERE id=:id",{"id":packet["outcome_id"]})=="CLAIMED","Unexpected owner fallback state")
                require(scalar(c,"SELECT count(*) FROM public.commercial_outcome_reviews WHERE outcome_id=:id",{"id":packet["outcome_id"]})==0,"Unexpected receipt")
                checks+=2
        check("reviewer",404,method="GET",route=path+"/receipt")
        inspected=check("reviewer",200,method="GET").json()
        require(inspected["expected_digest"]==packet["outcome_digest"],"Inspection digest mismatch")
        check("same",404,data=body)
        check("reviewer",404,data=body,route=path.replace(packet["outcome_id"],"missing-outcome"))
        check("reviewer",409,data={**body,"expected_digest":"0"*64})
        with owner.begin() as c:
            identity(c)
            c.execute(text("UPDATE public.commercial_task_review_grants SET active=false WHERE task_id=:t AND reviewer_id='commercial-native-reviewer'"),{"t":packet["task_id"]})
        try:
            check("reviewer",404,data=body)
            unchanged()
        finally:
            with owner.begin() as c:
                identity(c)
                c.execute(text("UPDATE public.commercial_task_review_grants SET active=true WHERE task_id=:t AND reviewer_id='commercial-native-reviewer'"),{"t":packet["task_id"]})
        with owner.begin() as c:
            identity(c)
            original=scalar(c,"SELECT content_hash FROM public.evidence_objects WHERE id=:id",{"id":packet["secondary"]})
            c.execute(text("UPDATE public.evidence_objects SET content_hash=:v WHERE id=:id"),{"v":"0"*64,"id":packet["secondary"]})
        try:
            check("reviewer",409,data=body)
            unchanged()
        finally:
            with owner.begin() as c:
                identity(c)
                c.execute(text("UPDATE public.evidence_objects SET content_hash=:v WHERE id=:id"),{"v":original,"id":packet["secondary"]})
        with owner.begin() as c:
            identity(c)
            c.exec_driver_sql(f"REVOKE EXECUTE ON FUNCTION public.{FN}(text,text,text) FROM {REVIEWER}")
        check("reviewer",404,data=body)
        unchanged()
        with owner.begin() as c:
            identity(c)
            c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION public.{FN}(text,text,text) TO {REVIEWER}")
        with owner.begin() as c:
            identity(c)
            rotated=token_hex(32)
            c.exec_driver_sql(f"ALTER ROLE {REVIEWER} PASSWORD '{rotated}'")
        try:
            check("reviewer",503,data=body)
            unchanged()
        finally:
            with owner.begin() as c:
                identity(c)
                c.exec_driver_sql(f"ALTER ROLE {REVIEWER} PASSWORD '{passwords[REVIEWER]}'")
        barrier=Barrier(2,timeout=5)
        def submit():
            barrier.wait()
            return request("reviewer",data=body)
        with ThreadPoolExecutor(max_workers=2) as pool:
            fs=[pool.submit(submit) for _ in range(2)]
            responses=[f.result(timeout=30) for f in fs]
        require(sorted(r.status_code for r in responses)==[201,409],"Restricted HTTP review did not commit exactly once")
        checks+=2
        receipt=next(r.json() for r in responses if r.status_code==201)
        require(receipt["outcome_digest"]==packet["outcome_digest"] and receipt["physical_outcome_verified"] is False and receipt["payable"] is False,"Review exceeded authority")
        check("reviewer",409,data=body)
        recovered=check("reviewer",200,method="GET",route=path+"/receipt")
        historical=recovered.json()
        require(recovered.headers["cache-control"]=="no-store" and historical["receipt_state"]=="RECORDED"
                and historical["outcome_digest"]==packet["outcome_digest"] and not historical["current_evidence_verified"]
                and not historical["payable"],"Historical review receipt mismatch")
        check("same",404,method="GET",route=path+"/receipt")
        with owner.begin() as c:
            identity(c)
            c.execute(text("UPDATE public.commercial_task_review_grants SET active=false WHERE task_id=:t AND reviewer_id='commercial-native-reviewer'"),{"t":packet["task_id"]})
        try:
            check("reviewer",404,method="GET",route=path+"/receipt")
        finally:
            with owner.begin() as c:
                identity(c)
                c.execute(text("UPDATE public.commercial_task_review_grants SET active=true WHERE task_id=:t AND reviewer_id='commercial-native-reviewer'"),{"t":packet["task_id"]})
        require(check("reviewer",200,method="GET",route=path+"/receipt").json()==historical,"Historical receipt changed")
        with owner.connect() as c:
            identity(c)
            require(scalar(c,"SELECT count(*) FROM public.commercial_outcome_reviews WHERE outcome_id=:id AND outcome_digest=:d AND reviewer_id='commercial-native-reviewer'",{"id":packet["outcome_id"],"d":packet["outcome_digest"]})==1,"Receipt mismatch")
            require(scalar(c,"SELECT state FROM public.work_outcomes WHERE id=:id",{"id":packet["outcome_id"]})=="DOCUMENTED","Outcome state mismatch")
            require(scalar(c,"SELECT state FROM public.work_tasks WHERE id=:id",{"id":packet["task_id"]})=="EVIDENCE_PENDING","Task exceeded authority")
            require(scalar(c,"SELECT count(*) FROM public.settlements WHERE task_id=:id",{"id":packet["task_id"]})==0,"Unexpected settlement")
            checks+=4
        return {"mediated_review_http_and_state_checks":checks,"concurrent_http_statuses":[201,409],
                "definer_catalog_and_denial_checks":definer_checks,
                "no_owner_write_fallback":True,"trusted_owner_packet_assembly":True,
                "production_authorized":False}
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server.kill();server.wait(timeout=5)
        cleanup(owner)

def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and engine.dialect.name=="postgresql","Disposable native lab required")
    check_database(engine,managed=True)
    try:
        result=run(engine)
    except Exception:
        raise RuntimeError("Restricted review HTTP qualification failed") from None
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    main()
