"""Live Chromium fixture, using the qualified sealed lifecycle without a second ledger.

Explicit fresh disposable aranya_lab only. The browser can read the final
canonical status; mutation routes are absent. Tokens are temporary, not logged.
"""
import json
import os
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

if __name__=="__main__":
    run(on_qualified=serve)
