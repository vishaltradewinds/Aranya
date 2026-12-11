"""Live Chromium fixture, using the qualified sealed lifecycle without a second ledger.

Explicit fresh disposable aranya_lab only. The browser can read the final
canonical status; mutation routes are absent. Tokens are temporary, not logged.
"""
import argparse
import json
import os
import threading
from pathlib import Path
import uvicorn
from fastapi.middleware.cors import CORSMiddleware
from .db_security_probe import require,identity,scalar
from .forest_identity_record_lab import A,B,TARGET
from .forest_identity_admin_lab import build_admin_app
from .forest_identity_sealed_login_lab import run,REACTIVATE_RID

TOKEN_FILE=Path("/tmp/aranya-forest-identity-browser-tokens.json")

def serve(admin,readers,trust,request,sign):
    require(request.request_id==REACTIVATE_RID,"Wrong browser fixture")
    with admin.connect() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM forest_identity_receipts")==5
                and scalar(c,"SELECT count(*) FROM forest_identity_consents")==6
                and scalar(c,"SELECT epoch FROM forest_identity_epochs WHERE user_id=:u",{"u":TARGET})==2,
                "Completed sealed lifecycle required")
    app=build_admin_app(admin,readers,trust,request,status_only=True)
    require(all(not getattr(route,"methods",set()) or "POST" not in route.methods for route in app.routes),
            "Mutation route exposed")
    app.add_middleware(CORSMiddleware,allow_origins=["http://127.0.0.1:3000","http://localhost:3000"],
                       allow_methods=["GET"],allow_headers=["Authorization"])
    @app.get("/health/ready")
    def ready():return {"ready":True,"synthetic":True}
    fd=os.open(TOKEN_FILE,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"w") as output:
            json.dump({"initiator":sign(A),"approver":sign(B),"unauthorized":sign(TARGET)},output)
        uvicorn.run(app,host="0.0.0.0",port=8000,access_log=False,log_level="warning")
    finally:TOKEN_FILE.unlink(missing_ok=True)

def serve_governed(admin,readers,trust,request,ca,cb,sign):
    """Live recording only; shutdown after independent canonical assertions."""
    require(request.request_id==REACTIVATE_RID,"Wrong governed browser fixture")
    with admin.connect() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM forest_identity_receipts")==4
                and scalar(c,"SELECT count(*) FROM forest_identity_consents")==4
                and scalar(c,"SELECT epoch FROM forest_identity_epochs WHERE user_id=:u",{"u":TARGET})==1,
                "Prepared reactivation fixture required")
    app=build_admin_app(admin,readers,trust,request,governed=True)
    posts={route.path for route in app.routes if "POST" in getattr(route,"methods",set())}
    require(posts=={"/fixture/forest/administration/{request_id}/request",
                    "/fixture/forest/administration/{request_id}/approve"},"Unexpected recording surface")
    app.add_middleware(CORSMiddleware,allow_origins=["http://127.0.0.1:3000","http://localhost:3000"],
                       allow_methods=["GET","POST"],allow_headers=["Authorization"])
    @app.get("/health/ready")
    def ready():return {"ready":True,"synthetic":True}
    # No HTTP shutdown/execution route. Only the independent test runner can
    # signal this disposable process through the container filesystem.
    done=Path("/tmp/aranya-forest-governed-browser-complete")
    require(not done.exists(),"Stale browser completion marker")
    http=uvicorn.Server(uvicorn.Config(app,host="0.0.0.0",port=8000,access_log=False,log_level="warning"))
    def watch():
        import time
        deadline=time.monotonic()+105
        while time.monotonic()<deadline and not done.exists():time.sleep(.1)
        http.should_exit=True
    watcher=threading.Thread(target=watch,daemon=True)
    fd=os.open(TOKEN_FILE,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"w") as output:
            json.dump({"initiator":ca,"approver":cb,"unauthorized":sign(TARGET)},output)
        watcher.start()
        http.run()
        require(done.is_file(),"Browser qualification did not complete")
    finally:
        TOKEN_FILE.unlink(missing_ok=True)
        done.unlink(missing_ok=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--governed",action="store_true")
    args=parser.parse_args()
    if args.governed:
        print(json.dumps(run(on_prepared=serve_governed),sort_keys=True),flush=True)
    else:run(on_qualified=serve)
