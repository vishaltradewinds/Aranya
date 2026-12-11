"""Bounded process bridge for disposable exact-image qualification only.

The shared private directory is synthetic test orchestration, not an API
endpoint or a production control plane. Only fixed uvicorn commands and
four validated application-profile variables can cross this boundary.
"""
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

ROOT=Path("/qualification-control")
KEYS=("ARANYA_LAB_COMMERCIAL_EPOCH_READ_KEY","ARANYA_LAB_EPOCH_WRITE_OPERATION",
      "ARANYA_LAB_EPOCH_WRITE_OBJECT","ARANYA_LAB_EPOCH_WRITE_PASSWORD")
OPERATIONS=("transition","review","handover")
HEX=re.compile(r"[0-9a-f]{64}")
OBJECT=re.compile(r"[A-Za-z0-9_-]{1,128}")

def require(ok):
    if not ok:
        raise RuntimeError("Invalid isolated epoch process bridge state")

def validate(request):
    require(type(request) is dict and set(request)=={"host","profile"})
    profile=request["profile"]
    require(type(profile) is dict)
    if request["host"]=="127.0.0.1":
        require(not profile)
        return "prepare",{}
    require(request["host"]=="0.0.0.0" and set(profile)==set(KEYS))
    key,op,obj,password=(profile[k] for k in KEYS)
    require(all(type(v) is str for v in (key,op,obj,password)))
    require(HEX.fullmatch(key) and op in OPERATIONS and OBJECT.fullmatch(obj) and HEX.fullmatch(password))
    return op,profile

def atomic(path,data):
    temporary=path.with_suffix(".tmp")
    fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as stream:
        json.dump(data,stream)
    temporary.rename(path)

def wait_for(path,seconds):
    deadline=time.monotonic()+seconds
    while not path.is_file() and time.monotonic()<deadline:
        time.sleep(.1)
    require(path.is_file())

def shutdown(child):
    if child.poll() is None:
        child.terminate()
        try:child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            raise RuntimeError("Forced epoch process termination")
    require(child.returncode in (0,-15,143))

def main():
    from .db import RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and RUNTIME.commercial_epoch_read_key is None)
    require(os.getuid()==10001 and ROOT.is_dir() and (ROOT.stat().st_mode & 0o077)==0)
    require(not any(k in os.environ for k in KEYS))
    require(not __import__("importlib.util",fromlist=["find_spec"]).find_spec("httpx"))
    def terminate(*_):
        raise SystemExit(1)
    signal.signal(signal.SIGTERM,terminate)
    signal.signal(signal.SIGINT,terminate)
    opener=build_opener(ProxyHandler({}))
    atomic(ROOT/"bridge-ready.json",{"ready":True})
    for expected in ("prepare",*OPERATIONS):
        request=ROOT/"request.json"
        wait_for(request,180)
        require(not request.is_symlink() and request.stat().st_size<=4096)
        data=json.loads(request.read_text())
        request.unlink()
        op,profile=validate(data)
        require(op==expected)
        child=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host",data["host"],
                                "--port","8000","--no-access-log"],env={**os.environ,**profile},
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        del data,profile
        try:
            deadline=time.monotonic()+30
            while time.monotonic()<deadline and child.poll() is None:
                try:
                    with opener.open("http://127.0.0.1:8000/health/ready",timeout=2) as response:
                        if response.status==200:break
                except (OSError,ValueError):pass
                time.sleep(.2)
            else:raise RuntimeError("Exact epoch API startup failed")
            atomic(ROOT/"ready.json",{"operation":op})
            wait_for(ROOT/"stop.json",150)
            require(child.poll() is None)
            (ROOT/"stop.json").unlink()
        finally:
            shutdown(child)
        print(json.dumps({"exact_epoch_api_operation":op,"clean_runtime":True,"production_authorized":False}),flush=True)
        atomic(ROOT/"stopped.json",{"operation":op})
    wait_for(ROOT/"finished.json",30)
    (ROOT/"finished.json").unlink()

if __name__=="__main__":
    main()
