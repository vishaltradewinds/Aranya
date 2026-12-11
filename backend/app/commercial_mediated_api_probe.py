"""Real loopback HTTP qualification using restricted task mutation connections.

Reuse the prior disposable role installer and function. Separate API process,
same synthetic database, no production role changes. No credentials in output.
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
from .commercial_write_probe import ACTORS,setup,cleanup,create_task,inspect_definer

def run(owner):
    roles=tuple(ACTORS)
    tasks={role:create_task(*ACTORS[role]) for role in roles}
    passwords={role:token_hex(32) for role in roles}
    setup(owner,passwords)
    server=None
    checks=0
    try:
        definer_checks=inspect_definer(owner)
        env={**os.environ,"ARANYA_LAB_COMMERCIAL_MEDIATION":"true",
             "ARANYA_LAB_COMMERCIAL_WRITER_A":passwords[roles[0]],
             "ARANYA_LAB_COMMERCIAL_WRITER_B":passwords[roles[1]]}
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
                raise RuntimeError("Mediated API did not become ready")
        tokens={role:issue_token(Principal(actor,org,Role.PRODUCER),expires_minutes=5)
                for role,(actor,org) in ACTORS.items()}
        def request(role,task,target):
            with httpx.Client(timeout=20,trust_env=False,follow_redirects=False) as client:
                return client.post(base+"/api/v1/work/tasks/"+task+"/state",json={"state":target},
                    headers={"Authorization":"Bearer "+tokens[role]})
        def check(role,task,target,want):
            nonlocal checks
            r=request(role,task,target)
            require(r.status_code==want,f"Mediated API expected {want}, got {r.status_code}")
            if want==200:
                require(r.json()["id"]==task and r.json()["state"]==target,"Mediated response mismatch")
            checks+=1
        def state(task):
            with owner.connect() as c:
                identity(c)
                return scalar(c,"SELECT state FROM public.work_tasks WHERE id=:t",{"t":task})
        a,b=roles
        ta,tb=tasks[a],tasks[b]
        check(a,tb,"ACCEPTED",404)
        check(b,ta,"ACCEPTED",404)
        check(a,ta,"COMPLETED",409)
        check(a,ta,"CANCELLED",409)
        check(a,ta,"ACCEPTED",200)
        check(a,ta,"ACCEPTED",409)
        # Revocation on current actor is checked again at request time.
        actor,org=ACTORS[a]
        with owner.begin() as c:
            identity(c)
            require(c.execute(text("UPDATE public.users SET active=false WHERE id=:u AND organization_id=:o"),
                {"u":actor,"o":org}).rowcount==1,"Fixture revocation failed")
        try:
            check(a,ta,"IN_PROGRESS",403)
        finally:
            with owner.begin() as c:
                identity(c)
                require(c.execute(text("UPDATE public.users SET active=true WHERE id=:u AND organization_id=:o"),
                    {"u":actor,"o":org}).rowcount==1,"Fixture restoration failed")
        barrier=Barrier(2,timeout=5)
        def submit():
            barrier.wait()
            return request(a,ta,"IN_PROGRESS")
        with ThreadPoolExecutor(max_workers=2) as pool:
            fs=[pool.submit(submit) for _ in range(2)]
            responses=[f.result(timeout=30) for f in fs]
        require(sorted(r.status_code for r in responses)==[200,409],"Concurrent API transition did not commit exactly once")
        checks+=2
        check(a,ta,"EVIDENCE_PENDING",200)
        # Explicitly remove the restricted writer's ability to execute.
        # The owner connection still works; failure must not fall back to it.
        with owner.begin() as c:
            identity(c)
            c.exec_driver_sql(f"REVOKE EXECUTE ON FUNCTION public.aranya_probe_commercial_transition(text,text) FROM {b}")
        check(b,tb,"ACCEPTED",404)
        require(state(tb)=="OPEN","Owner-write fallback occurred")
        checks+=1
        with owner.begin() as c:
            identity(c)
            c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION public.aranya_probe_commercial_transition(text,text) TO {b}")
        check(b,tb,"ACCEPTED",200)
        # Break authentication independently of the API's identity lookup.
        rotated=token_hex(32)
        with owner.begin() as c:
            identity(c)
            c.exec_driver_sql(f"ALTER ROLE {b} PASSWORD '{rotated}'")
        check(b,tb,"IN_PROGRESS",503)
        require(state(tb)=="ACCEPTED" and state(ta)=="EVIDENCE_PENDING","Unexpected task mutation")
        checks+=1
        return {"mediated_api_checks":checks,"direct_actor_writer_logins":2,
            "concurrent_http_statuses":[200,409],"no_owner_write_fallback":True,
            "definer_catalog_and_denial_checks":definer_checks,
            "owner_identity_and_response_reads":True,"other_mutation_routes_mediated":False,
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
        raise RuntimeError("Restricted API mediation qualification failed") from None
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    main()
