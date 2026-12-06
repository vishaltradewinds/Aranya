"""Real application HTTP mutation acceptance on a third synthetic object.

The dedicated role and SQL routine are installed by the native writer probe.
The ordinary API runs in a separate process, scoped to one object and operation.
No production authentication or owner-write fallback is enabled.
"""
import os,sys,time,subprocess
import httpx,jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from .commercial_epoch_http_lab import PROFILES
from .commercial_identity_token import ISSUER,AUDIENCE
from .department_token import KEY_ID
from .auth import Principal,Role,issue_token
from .db_security_probe import identity,require,scalar

def qualify_application(owner,engine,password,params,expected):
    actor,org,role,operation,_=PROFILES[engine.url.username]
    if operation=="transition":
        object_id=params["task"]; path=f"/work/tasks/{object_id}/state"
        body={"state":params["target"]}; table="work_tasks"; initial="OPEN"; receipt=None; receipt_key=None
        other_path="/work/tasks/ART-000000000000/state"
        success=200
    elif operation=="review":
        object_id=params["outcome"]; path=f"/work/tasks/{params['task']}/outcomes/{object_id}/review"
        body={"expected_digest":params["digest"],"note":params["note"]}
        table="work_outcomes"; initial="CLAIMED"; receipt="commercial_outcome_reviews"; receipt_key="outcome_id"
        other_path=f"/work/tasks/{params['task']}/outcomes/ARO-000000000000/review"
        success=201
    else:
        object_id=params["handover"]; path=f"/transactions/handovers/{object_id}/accept"
        body={"expected_digest":params["digest"],"notes":params["note"]}
        table="handovers"; initial="PENDING_ACCEPTANCE"; receipt="commercial_handover_acknowledgements"; receipt_key="handover_id"
        other_path="/transactions/handovers/ARH-000000000000/accept"
        success=200
    def persisted(state,count):
        with owner.connect() as c:
            identity(c)
            require(scalar(c,f"SELECT state FROM public.{table} WHERE id=:id",{"id":object_id})==state,"Application state mismatch")
            if receipt:
                require(scalar(c,f"SELECT count(*) FROM public.{receipt} WHERE {receipt_key}=:id",{"id":object_id})==count,"Application receipt mismatch")
    key=Ed25519PrivateKey.generate()
    raw=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()
    def headers(epoch=4,**changes):
        now=int(time.time())
        claims=dict(sub=actor,org=org,role=role,epoch=epoch,iat=now,exp=now+120,iss=ISSUER,aud=AUDIENCE)
        claims.update(changes)
        return {"Authorization":"Bearer "+jwt.encode(claims,key,algorithm="EdDSA",headers={"kid":KEY_ID})}
    env={**os.environ,"ARANYA_LAB_COMMERCIAL_EPOCH_READ_KEY":raw,
         "ARANYA_LAB_EPOCH_WRITE_OPERATION":operation,"ARANYA_LAB_EPOCH_WRITE_OBJECT":object_id,
         "ARANYA_LAB_EPOCH_WRITE_PASSWORD":password}
    server=None
    checks=0
    try:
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
                raise RuntimeError("Epoch mutation application not ready")
            def call(route,h,want,payload=body):
                nonlocal checks
                response=client.post(base+"/api/v1"+route,headers=h,json=payload)
                allowed=(want,) if isinstance(want,int) else want
                require(response.status_code in allowed,f"Epoch application mutation {operation}: expected {allowed}, got {response.status_code}")
                checks+=1
                return response.json()
            persisted(initial,0);checks+=1
            call(path,{},401)
            old={"Authorization":"Bearer "+issue_token(Principal(actor,org,Role(role)),expires_minutes=5)}
            call(path,old,401)
            call(path,headers(3),403)
            call(path,headers(org="other"),403)
            call(other_path,headers(),503)
            call("/journeys",headers(),503,{"message":"Synthetic intent"})
            persisted(initial,0);checks+=1
            result=call(path,headers(),success)
            require(result["state"]==expected,"Application response state mismatch")
            require(result["outcome_id" if operation=="review" else "id"]==object_id,"Application response identity mismatch");checks+=1
            persisted(expected,1);checks+=1
            call(path,headers(),(404,409))
            persisted(expected,1);checks+=1
        return checks
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
