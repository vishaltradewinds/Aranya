"""Real application HTTP qualification for the isolated commercial epoch profile.

Runs only inside the disposable native PostgreSQL lab. Reuses the existing
application, synthetic fixture generators, identity boundary and signed token
profile; does not mount a duplicate domain or issue production credentials.
"""
import json
import os
import subprocess
import sys
import time

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from sqlalchemy import text

from .auth import Principal,Role,issue_token
from .commercial_identity_token import ISSUER,AUDIENCE
from .department_token import KEY_ID
from .commercial_write_probe import create_task
from .db_security_probe import identity,require,scalar

A="commercial-native-owner"
B="commercial-native-foreign"
OA="commercial-native-a"
OB="commercial-native-b"

def run(owner):
    from .db import RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.environment=="test" and RUNTIME.simulation
            and owner.dialect.name=="postgresql" and RUNTIME.commercial_epoch_read_key is None,
            "Disposable native lab required")
    task_a=create_task(A,OA)
    task_b=create_task(B,OB)
    with owner.begin() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM public.commercial_identity_epochs WHERE user_id IN (:a,:b)",
                       {"a":A,"b":B})==0,"Unexpected epoch fixtures")
        journey_a=scalar(c,"SELECT journey_id FROM public.work_tasks WHERE id=:id",{"id":task_a})
        journey_b=scalar(c,"SELECT journey_id FROM public.work_tasks WHERE id=:id",{"id":task_b})
        require(journey_a!=journey_b,"Unexpected scope overlap")
        for actor in (A,B):
            c.execute(text("INSERT INTO public.commercial_identity_epochs(user_id,epoch) VALUES (:id,3)"),{"id":actor})
    server=None
    checks=0
    key=Ed25519PrivateKey.generate()
    raw=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()
    def headers(actor=A,org=OA,epoch=3,**changes):
        now=int(time.time())
        claims=dict(sub=actor,org=org,role="PRODUCER",epoch=epoch,iat=now,exp=now+120,iss=ISSUER,aud=AUDIENCE)
        claims.update(changes)
        return {"Authorization":"Bearer "+jwt.encode(claims,key,algorithm="EdDSA",headers={"kid":KEY_ID})}
    def state(active,epoch):
        with owner.begin() as c:
            identity(c)
            # Match the canonical lifecycle lock order; fixture mutation only.
            require(c.execute(text("UPDATE public.users SET active=:active WHERE id=:id"),
                              {"id":A,"active":active}).rowcount==1,"Fixture actor missing")
            require(c.execute(text("UPDATE public.commercial_identity_epochs SET epoch=:epoch WHERE user_id=:id"),
                              {"id":A,"epoch":epoch}).rowcount==1,"Fixture epoch missing")
    try:
        env={**os.environ,"ARANYA_LAB_COMMERCIAL_EPOCH_READ_KEY":raw}
        server=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8001","--no-access-log"],
                                env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        base="http://127.0.0.1:8001"
        with httpx.Client(timeout=8,trust_env=False,follow_redirects=False) as client:
            deadline=time.monotonic()+30
            while time.monotonic()<deadline and server.poll() is None:
                try:
                    if client.get(base+"/health/ready").status_code==200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(.25)
            else:
                raise RuntimeError("Epoch application did not become ready")
            def call(method,path,h,want,**kw):
                nonlocal checks
                response=client.request(method,base+"/api/v1"+path,headers=h,**kw)
                require(response.status_code==want,f"Epoch application expected {want}, got {response.status_code}: {method} {path}")
                checks+=1
                return response.json()
            old=headers()
            foreign=headers(B,OB)
            session="/ai/session"
            legacy={"Authorization":"Bearer "+issue_token(Principal(A,OA,Role.PRODUCER),expires_minutes=5)}
            call("GET",session,{},401)
            call("GET",session,legacy,401)
            call("GET",session,headers(aud="foreign"),401)
            call("GET",session,headers(org="foreign"),403)
            call("GET",session,headers(role="ADMIN"),403)
            call("GET",session,headers(epoch=2),403)
            require(call("GET",session,old,200)["user_id"]==A,"Wrong session actor")
            require(call("GET",session,foreign,200)["user_id"]==B,"Wrong foreign session")
            call("GET","/networks",old,200)
            call("GET","/journeys",old,200)
            require(call("GET","/journeys/"+journey_a,old,200)["id"]==journey_a,"Journey mismatch")
            call("GET","/journeys/"+journey_b,old,404)
            call("GET","/work/tasks",old,200,params={"journey_id":journey_a})
            call("GET","/work/tasks",old,404,params={"journey_id":journey_b})
            require(call("GET","/work/tasks/"+task_a,old,200)["id"]==task_a,"Task mismatch")
            call("GET","/work/tasks/"+task_b,old,404)
            call("GET","/work/tasks/"+task_a+"/recovery",old,200)
            call("GET","/transactions/handovers",old,200)
            call("POST","/work/tasks/"+task_a+"/state",old,503,json={"state":"ACCEPTED"})
            call("POST","/networks",old,503,json={"name":"Epoch fixture","network_type":"FPO"})
            call("POST","/journeys",old,503,json={"message":"I have bamboo"})
            call("POST","/ai/understand",old,503,json={"message":"I have bamboo"})
            call("GET","/forest/units/missing/context",old,401)
            # Separate forest authentication is still evaluated with its own profile.
            forest={"Authorization":"Bearer "+issue_token(Principal("missing","missing",Role.FOREST_FIELD),expires_minutes=5)}
            call("GET","/forest/units/missing/context",forest,404)
            call("GET",session,forest,401)
            state(False,4)
            call("GET",session,old,403)
            call("GET","/work/tasks/"+task_a,headers(epoch=4),403)
            state(True,5)
            call("GET",session,old,403)
            call("GET","/work/tasks/"+task_a,headers(epoch=4),403)
            fresh=headers(epoch=5)
            call("GET",session,fresh,200)
            call("GET","/work/tasks/"+task_a,fresh,200)
            call("GET","/work/tasks/"+task_b,fresh,404)
            call("GET","/work/tasks/"+task_b,foreign,200)
        with owner.connect() as c:
            identity(c)
            require(scalar(c,"SELECT state FROM public.work_tasks WHERE id=:id",{"id":task_a})=="OPEN","Read-only profile mutated task")
            checks+=1
        return {"epoch_application_http_checks":checks,"real_http":True,"production_authorized":False}
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
        with owner.begin() as c:
            identity(c)
            c.execute(text("UPDATE public.users SET active=true WHERE id=:id"),{"id":A})
            c.execute(text("DELETE FROM public.commercial_identity_epochs WHERE user_id IN (:a,:b)"),{"a":A,"b":B})

if __name__=="__main__":
    from .db import engine
    print(json.dumps(run(engine),sort_keys=True))
