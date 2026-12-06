"""Real Chromium mutation fixture using existing restricted writer probes.

Only the disposable native combined laboratory. Three independently prepared
objects, one temporary API process and epoch-specific login at a time.
"""
import json,os,sys,time,subprocess
from contextlib import contextmanager
from pathlib import Path
from secrets import token_hex
import httpx,jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from sqlalchemy import create_engine,text
from sqlalchemy.pool import NullPool
from .commercial_identity_token import ISSUER,AUDIENCE
from .department_token import KEY_ID
from .commercial_epoch_http_lab import PROFILES
from .commercial_epoch_writer_probe import qualify
from .db_security_probe import identity,require,scalar,expect_sqlstate
from . import commercial_write_probe as task
from . import commercial_review_write_probe as review
from . import commercial_handover_write_probe as hand

ROOT=Path("/tmp/aranya-epoch-mutation-browser")

@contextmanager
def api(env,host):
    if os.environ.get("ARANYA_EPOCH_RUNTIME_BRIDGE")=="1":
        from .commercial_epoch_runtime_bridge import ROOT as control,KEYS,atomic,wait_for,validate
        profile={k:env[k] for k in KEYS if k in env}
        request={"host":host,"profile":profile}
        operation,_=validate(request)
        atomic(control/"request.json",request)
        wait_for(control/"ready.json",45)
        ready=control/"ready.json"
        require(json.loads(ready.read_text())=={"operation":operation},"Wrong API bridge acknowledgement")
        ready.unlink()
        try:
            yield
        finally:
            atomic(control/"stop.json",{"stop":True})
            wait_for(control/"stopped.json",30)
            stopped=control/"stopped.json"
            require(json.loads(stopped.read_text())=={"operation":operation},"Wrong API bridge shutdown")
            stopped.unlink()
        return
    child=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host",host,"--port","8000","--no-access-log"],
                           env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        with httpx.Client(timeout=2,trust_env=False) as client:
            deadline=time.monotonic()+30
            while time.monotonic()<deadline and child.poll() is None:
                try:
                    if client.get("http://127.0.0.1:8000/health/ready").status_code==200:break
                except httpx.HTTPError:pass
                time.sleep(.25)
            else:raise RuntimeError("Browser fixture API not ready")
        yield
    finally:
        if child.poll() is None:
            child.terminate()
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:child.kill();child.wait()

def browser_callback(owner,engine,password,record,operation,other_id):
    actor,org,role,actual,_=PROFILES[engine.url.username]
    require(actual==operation,"Wrong browser writer")
    object_id=record["object_id"]
    key=Ed25519PrivateKey.generate()
    raw=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()
    def token(epoch):
        now=int(time.time())
        return jwt.encode(dict(sub=actor,org=org,role=role,epoch=epoch,iat=now,exp=now+300,iss=ISSUER,aud=AUDIENCE),
                          key,algorithm="EdDSA",headers={"kid":KEY_ID})
    env={**os.environ,"ARANYA_LAB_COMMERCIAL_EPOCH_READ_KEY":raw,"ARANYA_LAB_EPOCH_WRITE_OPERATION":operation,
         "ARANYA_LAB_EPOCH_WRITE_OBJECT":object_id,"ARANYA_LAB_EPOCH_WRITE_PASSWORD":password}
    token_path=ROOT/(operation+".json")
    done=ROOT/(operation+".done")
    data={**record,"token":token(4),"stale":token(3),"other_id":other_id}
    del key
    table,initial,expected,receipt,ref={
        "transition":("work_tasks","OPEN","ACCEPTED",None,None),
        "review":("work_outcomes","CLAIMED","DOCUMENTED","commercial_outcome_reviews","outcome_id"),
        "handover":("handovers","PENDING_ACCEPTANCE","ACCEPTED","commercial_handover_acknowledgements","handover_id"),
    }[operation]
    def persisted(state,count):
        with owner.connect() as c:
            identity(c)
            require(scalar(c,f"SELECT state FROM public.{table} WHERE id=:id",{"id":object_id})==state,"Browser committed state mismatch")
            require(scalar(c,f"SELECT state FROM public.{table} WHERE id=:id",{"id":other_id})==initial,"Unscoped object changed")
            if receipt:
                require(scalar(c,f"SELECT count(*) FROM public.{receipt} WHERE {ref}=:id",{"id":object_id})==count,"Browser receipt count mismatch")
                require(scalar(c,f"SELECT count(*) FROM public.{receipt} WHERE {ref}=:id",{"id":other_id})==0,"Unscoped receipt created")
    persisted(initial,0)
    try:
        with api(env,"0.0.0.0"):
            temp=token_path.with_suffix(".tmp")
            fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"w") as f:json.dump(data,f)
            temp.rename(token_path)
            deadline=time.monotonic()+100
            while not done.exists() and time.monotonic()<deadline:time.sleep(.2)
            require(done.exists(),"Browser completion signal missing")
            persisted(expected,1)
            if receipt:
                with owner.begin() as c:
                    identity(c)
                    for command in ("UPDATE","DELETE"):
                        sql=(f"UPDATE public.{receipt} SET note=note WHERE {ref}='{object_id}'" if command=="UPDATE"
                             else f"DELETE FROM public.{receipt} WHERE {ref}='{object_id}'")
                        expect_sqlstate(c,sql,"23514")
                persisted(expected,1)
        print(json.dumps({"epoch_browser_mutation":operation,"persistent_state_verified":True,
                          "unscoped_object_unchanged":True,"receipt_immutable":receipt is not None,"production_authorized":False}),flush=True)
    finally:
        token_path.unlink(missing_ok=True);done.unlink(missing_ok=True)

def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and RUNTIME.commercial_epoch_read_key is None,"Disposable native lab required")
    ROOT.mkdir(mode=0o700)
    try:
        role=next(iter(task.ACTORS))
        actor,org=task.ACTORS[role]
        with api(dict(os.environ),"127.0.0.1"):
            ta=task.create_task(actor,org);tb=task.create_task(actor,org)
            ra=review.prepare(engine);rb=review.prepare(engine)
            ha=hand.prepare(engine);hb=hand.prepare(engine)
        with engine.connect() as c:
            identity(c)
            journeys={t:scalar(c,"SELECT journey_id FROM public.work_tasks WHERE id=:id",{"id":t}) for t in (ta,tb)}
        def run_probe(module,role,actor,params,record,other,fn,signature,mutation,args,expected,setup_args=()):
            roles=tuple(module.ACTORS) if module is task else module.ROLES
            passwords={r:token_hex(32) for r in roles}
            module.setup(engine,passwords,*setup_args)
            restricted=None
            try:
                restricted=create_engine(engine.url.set(username=role,password=passwords[role]),poolclass=NullPool,hide_parameters=True)
                qualify(engine,restricted,ddl=module.DDL,fn=fn,definer=module.DEFINER,role=role,actor=actor,
                        signature=signature,mutation=mutation,args=args,params=params,expected=expected,
                        browser_callback=lambda o,e,p:browser_callback(o,e,p,record,record["operation"],other))
            finally:
                if restricted is not None:restricted.dispose()
                module.cleanup(engine)
        run_probe(task,role,actor,{"task":ta,"target":"ACCEPTED"},
                  {"operation":"transition","object_id":ta,"journey_id":journeys[ta],"other_journey_id":journeys[tb]},tb,
                  task.FUNCTION,"p_task text,p_target text","    UPDATE public.work_tasks SET state=p_target",":task,:target","ACCEPTED")
        run_probe(review,review.REVIEWER,"commercial-native-reviewer",
                  {"outcome":ra["outcome_id"],"digest":ra["outcome_digest"],"note":"Synthetic review"},
                  {"operation":"review","object_id":ra["outcome_id"],"task_id":ra["task_id"],
                   "other_task_id":rb["task_id"],"digest":ra["outcome_digest"]},rb["outcome_id"],
                  review.FN,"p_outcome text,p_digest text,p_note text","    INSERT INTO public.commercial_outcome_reviews",
                  ":outcome,:digest,:note","DOCUMENTED",(ra,))
        run_probe(hand,hand.RECIPIENT,"commercial-native-receiver",
                  {"handover":ha["id"],"digest":ha["digest"],"note":"Synthetic acknowledgement"},
                  {"operation":"handover","object_id":ha["id"],"digest":ha["digest"]},hb["id"],
                  hand.FN,"p_handover text,p_digest text,p_note text","    INSERT INTO public.commercial_handover_acknowledgements",
                  ":handover,:digest,:note","ACCEPTED")
    finally:
        for p in ROOT.iterdir():p.unlink()
        ROOT.rmdir()
    if os.environ.get("ARANYA_EPOCH_RUNTIME_BRIDGE")=="1":
        from .commercial_epoch_runtime_bridge import ROOT as control,atomic
        atomic(control/"finished.json",{"finished":True})
if __name__=="__main__":
    main()
