"""Disposable real application browser fixture; no production authentication."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from sqlalchemy import text
from .db_security_probe import identity,require,scalar
from .commercial_identity_token import ISSUER,AUDIENCE
from .department_token import KEY_ID

A="commercial-native-owner"
B="commercial-native-foreign"
OA="commercial-native-a"
OB="commercial-native-b"
TOKEN_FILE=Path("/tmp/aranya-epoch-browser-tokens.json")

def state(active,epoch):
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test","Disposable lab required")
    with engine.begin() as c:
        identity(c)
        require(c.execute(text("UPDATE public.users SET active=:active WHERE id=:id AND organization_id=:org"),
                          {"active":active,"id":A,"org":OA}).rowcount==1,"Missing browser actor")
        require(c.execute(text("UPDATE public.commercial_identity_epochs SET epoch=:epoch WHERE user_id=:id"),
                          {"epoch":epoch,"id":A}).rowcount==1,"Missing browser epoch")

def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and RUNTIME.commercial_epoch_read_key is None,"Disposable lab required")
    with engine.begin() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM public.commercial_identity_epochs WHERE user_id IN (:a,:b)",
                       {"a":A,"b":B})==0,"Unexpected browser epochs")
        records={}
        for actor,org in ((A,OA),(B,OB)):
            require(scalar(c,"SELECT count(*) FROM public.users WHERE id=:id AND organization_id=:org AND role='PRODUCER' AND active",
                           {"id":actor,"org":org})==1,"Current browser actor required")
            row=c.execute(text("""SELECT t.id AS task_id,j.id AS journey_id
                FROM public.work_tasks t JOIN public.journeys j ON j.id=t.journey_id
                JOIN public.commercial_journey_scope s ON s.journey_id=j.id
                WHERE s.owner_id=:actor AND s.organization_id=:org AND j.stakeholder_id=:actor
                AND j.state='INTENT_CONFIRMED' AND t.state='OPEN'
                AND t.title='Synthetic restricted write proof'
                ORDER BY t.id LIMIT 1"""),{"actor":actor,"org":org}).mappings().one()
            records[actor]=dict(row)
            c.execute(text("INSERT INTO public.commercial_identity_epochs(user_id,epoch) VALUES (:id,3)"),{"id":actor})
    server=None
    try:
        key=Ed25519PrivateKey.generate()
        raw=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()
        def token(actor,org,epoch):
            now=int(time.time())
            return jwt.encode(dict(sub=actor,org=org,role="PRODUCER",epoch=epoch,iat=now,exp=now+300,iss=ISSUER,aud=AUDIENCE),
                              key,algorithm="EdDSA",headers={"kid":KEY_ID})
        fd=os.open(TOKEN_FILE,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as out:
            json.dump({"owner":token(A,OA,3),"stale":token(A,OA,2),"fresh":token(A,OA,5),
                       "foreign":token(B,OB,3),"owner_record":records[A],"foreign_record":records[B]},out)
        del key
        env={**os.environ,"ARANYA_LAB_COMMERCIAL_EPOCH_READ_KEY":raw}
        def terminate(*_):
            raise SystemExit(0)
        signal.signal(signal.SIGTERM,terminate)
        signal.signal(signal.SIGINT,terminate)
        server=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"],env=env)
        code=server.wait()
        if code:
            raise RuntimeError("Epoch application exited")
    finally:
        TOKEN_FILE.unlink(missing_ok=True)
        if server is not None and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
        with engine.begin() as c:
            identity(c)
            c.execute(text("UPDATE public.users SET active=true WHERE id=:id AND organization_id=:org"),{"id":A,"org":OA})
            c.execute(text("DELETE FROM public.commercial_identity_epochs WHERE user_id IN (:a,:b)"),{"a":A,"b":B})
if __name__=="__main__":
    main()
