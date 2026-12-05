"""Actual HTTP acceptance of evidence-backed handovers through restricted logins."""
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
from .commercial_handover_write_probe import RECIPIENT,FOREIGN,ROLES,FN,prepare,setup,cleanup,inspect_definer

def run(owner):
    packet=prepare(owner)
    passwords={role:token_hex(32) for role in ROLES}
    setup(owner,passwords)
    server=None
    checks=0
    try:
        definer_checks=inspect_definer(owner)
        env={**os.environ,"ARANYA_LAB_HANDOVER_MEDIATION":"true",
             "ARANYA_LAB_HANDOVER_RECIPIENT":passwords[RECIPIENT],
             "ARANYA_LAB_HANDOVER_FOREIGN":passwords[FOREIGN]}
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
                raise RuntimeError("Restricted handover API did not become ready")
        tokens={actor:issue_token(Principal("commercial-native-"+actor,org,Role.PRODUCER),expires_minutes=5)
                for actor,org in (("receiver","commercial-native-a"),("owner","commercial-native-a"),
                                  ("foreign","commercial-native-b"))}
        prefix="/api/v1/transactions/handovers/"+packet["id"]
        path=prefix+"/accept"
        body={"notes":"received","expected_digest":packet["digest"]}
        def request(actor,method="POST",data=None,route=None):
            with httpx.Client(timeout=20,trust_env=False,follow_redirects=False) as client:
                return client.request(method,base+(route or path),json=data,
                    headers={"Authorization":"Bearer "+tokens[actor]})
        def check(actor,code,method="POST",data=None,route=None):
            nonlocal checks
            r=request(actor,method,data,route)
            require(r.status_code==code,f"Restricted handover HTTP expected {code}, got {r.status_code}")
            checks+=1
            return r
        def unchanged():
            nonlocal checks
            with owner.connect() as c:
                identity(c)
                require(scalar(c,"SELECT state FROM public.handovers WHERE id=:id",{"id":packet["id"]})=="PENDING_ACCEPTANCE","Unexpected acceptance")
                require(scalar(c,"SELECT count(*) FROM public.commercial_handover_acknowledgements WHERE handover_id=:id",{"id":packet["id"]})==0,"Unexpected receipt")
                require(scalar(c,"SELECT state FROM public.work_tasks WHERE id=:id",{"id":packet["task"]})=="HANDOVER_PENDING","Unexpected task transition")
                checks+=3
        check("receiver",404,method="GET",route=prefix+"/receipt")
        inspected=check("receiver",200,method="GET",route=prefix+"/packet").json()
        require(inspected["packet_digest"]==packet["digest"],"Packet digest mismatch")
        check("foreign",404,data=body)
        check("owner",404,data=body)
        check("receiver",404,data=body,route=path.replace(packet["id"],"missing-handover"))
        check("receiver",409,data={**body,"expected_digest":"0"*64})
        check("receiver",409,data={})
        mutations=(
            ("UPDATE public.users SET active=:v WHERE id=:id","commercial-native-owner",False,True,404),
            ("UPDATE public.users SET active=:v WHERE id=:id","commercial-native-receiver",False,True,403),
            ("UPDATE public.handovers SET quantity=:v WHERE id=:id",packet["id"],3,2,409),
        )
        for stmt,key,bad,good,code in mutations:
            with owner.begin() as c:
                identity(c)
                require(c.execute(text(stmt),{"v":bad,"id":key}).rowcount==1,"Fixture mutation failed")
            try:
                check("receiver",code,data=body)
                unchanged()
            finally:
                with owner.begin() as c:
                    identity(c)
                    require(c.execute(text(stmt),{"v":good,"id":key}).rowcount==1,"Fixture restore failed")
        with owner.begin() as c:
            identity(c)
            original=scalar(c,"SELECT content_hash FROM public.evidence_objects WHERE id=:id",{"id":packet["secondary"]})
            c.execute(text("UPDATE public.evidence_objects SET content_hash=:v WHERE id=:id"),{"v":"0"*64,"id":packet["secondary"]})
        try:
            check("receiver",409,data=body)
            unchanged()
        finally:
            with owner.begin() as c:
                identity(c)
                c.execute(text("UPDATE public.evidence_objects SET content_hash=:v WHERE id=:id"),{"v":original,"id":packet["secondary"]})
        with owner.begin() as c:
            identity(c)
            c.exec_driver_sql(f"REVOKE EXECUTE ON FUNCTION public.{FN}(text,text,text) FROM {RECIPIENT}")
        check("receiver",404,data=body)
        unchanged()
        with owner.begin() as c:
            identity(c)
            c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION public.{FN}(text,text,text) TO {RECIPIENT}")
        with owner.begin() as c:
            identity(c)
            rotated=token_hex(32)
            c.exec_driver_sql(f"ALTER ROLE {RECIPIENT} PASSWORD '{rotated}'")
        try:
            check("receiver",503,data=body)
            unchanged()
        finally:
            with owner.begin() as c:
                identity(c)
                c.exec_driver_sql(f"ALTER ROLE {RECIPIENT} PASSWORD '{passwords[RECIPIENT]}'")
        barrier=Barrier(2,timeout=5)
        def submit():
            barrier.wait()
            return request("receiver",data=body)
        with ThreadPoolExecutor(max_workers=2) as pool:
            fs=[pool.submit(submit) for _ in range(2)]
            responses=[f.result(timeout=30) for f in fs]
        require(sorted(r.status_code for r in responses)==[200,409],"Restricted HTTP acknowledgement did not commit exactly once")
        checks+=2
        receipt=next(r.json() for r in responses if r.status_code==200)
        require(receipt["id"]==packet["id"] and receipt["state"]=="ACCEPTED"
                and receipt["accepted_by"]=="commercial-native-receiver" and receipt["accepted_at"],"Receipt response mismatch")
        check("receiver",409,data=body)
        recovered=check("receiver",200,method="GET",route=prefix+"/receipt")
        historical=recovered.json()
        require(recovered.headers["cache-control"]=="no-store" and historical["receipt_state"]=="RECORDED"
                and historical["packet_digest"]==packet["digest"] and not historical["current_evidence_verified"]
                and not historical["payable"],"Historical handover receipt mismatch")
        check("owner",404,method="GET",route=prefix+"/receipt")
        check("foreign",404,method="GET",route=prefix+"/receipt")
        with owner.begin() as c:
            identity(c)
            c.execute(text("UPDATE public.users SET active=false WHERE id='commercial-native-owner'"))
        try:
            require(check("receiver",200,method="GET",route=prefix+"/receipt").json()==historical,"Historical receipt unavailable after sender revocation")
        finally:
            with owner.begin() as c:
                identity(c)
                c.execute(text("UPDATE public.users SET active=true WHERE id='commercial-native-owner'"))
        with owner.connect() as c:
            identity(c)
            require(scalar(c,"SELECT count(*) FROM public.commercial_handover_acknowledgements WHERE handover_id=:id AND packet_digest=:d AND recipient_id='commercial-native-receiver' AND note='received'",{"id":packet["id"],"d":packet["digest"]})==1,"Receipt mismatch")
            require(scalar(c,"SELECT state FROM public.work_tasks WHERE id=:id",{"id":packet["task"]})=="EVIDENCE_PENDING","Task exceeded authority")
            require(scalar(c,"SELECT notes FROM public.handovers WHERE id=:id",{"id":packet["id"]})=="original terms","Original terms changed")
            require(scalar(c,"SELECT count(*) FROM public.settlements WHERE task_id=:id",{"id":packet["task"]})==0,"Unexpected settlement")
            checks+=4
        return {"mediated_handover_http_and_state_checks":checks,"concurrent_http_statuses":[200,409],
                "definer_catalog_and_denial_checks":definer_checks,
                "no_owner_write_fallback":True,"owner_response_read":True,
                "trusted_canonical_packet_assembly":True,"production_authorized":False}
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
        raise RuntimeError("Restricted handover HTTP qualification failed") from None
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    main()
