#!/usr/bin/env python3
"""Capture and verify an exact, hash-locked offline Python wheelhouse."""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, zipfile
from pathlib import Path

HEX=re.compile(r"^[0-9a-f]{64}$")
REQ=re.compile(r"^([A-Za-z0-9_.-]+)==([^\s;]+)(.*)$")
HASH=re.compile(r"--hash=sha256:([0-9a-f]{64})")

def digest(path: Path) -> str:
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""): h.update(block)
    return h.hexdigest()

def canonical(name: str) -> str:
    return re.sub(r"[-_.]+","-",name).lower()

def requirements(path: Path):
    rows={}
    for number,line in enumerate(path.read_text(encoding="utf-8").splitlines(),1):
        line=line.strip()
        if not line or line.startswith("#"): continue
        match=REQ.fullmatch(line)
        if not match: raise SystemExit(f"Unsupported requirement-lock syntax at line {number}")
        name,version,tail=match.groups()
        hashes=HASH.findall(tail)
        if not hashes or len(set(hashes))!=len(hashes): raise SystemExit(f"Missing/duplicate SHA-256 hashes at line {number}")
        key=canonical(name)
        if key in rows: raise SystemExit(f"Duplicate normalized requirement: {name}")
        rows[key]={"name":key,"version":version,"hashes":sorted(set(hashes))}
    if not rows: raise SystemExit("Empty Python wheel lock")
    return rows

def wheel_metadata(path: Path):
    if path.is_symlink() or not path.is_file() or path.suffix!=".whl": raise SystemExit(f"Unsafe/non-wheel input: {path.name}")
    with zipfile.ZipFile(path) as z:
        names=[n for n in z.namelist() if n.endswith(".dist-info/METADATA") and n.count("/") == 1]
        if len(names)!=1: raise SystemExit(f"Expected exactly one wheel METADATA file: {path.name}")
        text=z.read(names[0]).decode("utf-8")
    values={}
    for line in text.splitlines():
        if line.startswith(("Name: ","Version: ")):
            k,v=line.split(": ",1); values[k]=v
    if set(values)!={"Name","Version"}: raise SystemExit(f"Incomplete wheel metadata: {path.name}")
    return canonical(values["Name"]),values["Version"]

def validate(wheel_dir: Path, lock_path: Path, manifest_path: Path|None):
    req=requirements(lock_path)
    if not wheel_dir.is_dir() or wheel_dir.is_symlink(): raise SystemExit("Missing/unsafe wheelhouse directory")
    files=sorted(wheel_dir.iterdir())
    if any(p.is_symlink() or not p.is_file() or p.suffix!=".whl" for p in files): raise SystemExit("Wheelhouse contains non-wheel or unsafe entries")
    actual={}
    for path in files:
        name,version=wheel_metadata(path)
        if name in actual: raise SystemExit(f"Duplicate wheel distribution: {name}")
        if name not in req or req[name]["version"]!=version: raise SystemExit(f"Unpinned/incorrect wheel distribution: {path.name}")
        sha=digest(path)
        if sha not in req[name]["hashes"]: raise SystemExit(f"Wheel hash is not authorized by lock: {path.name}")
        actual[name]={"name":name,"version":version,"filename":path.name,"sha256":sha}
    if set(actual)!=set(req): raise SystemExit("Wheelhouse does not exactly satisfy the locked distribution set")
    records=sorted(actual.values(),key=lambda x:(x["name"],x["version"]))
    if manifest_path is not None:
        manifest={"schema":"aranya.python-wheelhouse.v1","requirements_lock_sha256":digest(lock_path),"wheel_count":len(records),"wheels":records,"production_authorized":False,"release_authorized":False}
        manifest_path.parent.mkdir(parents=True,exist_ok=True)
        manifest_path.write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    return records

def verify(wheel_dir: Path, lock_path: Path, manifest_path: Path):
    data=json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(data,dict) or data.get("schema")!="aranya.python-wheelhouse.v1": raise SystemExit("Unsupported Python wheelhouse manifest")
    if data.get("production_authorized") is not False or data.get("release_authorized") is not False: raise SystemExit("Unsafe wheelhouse authority flags")
    if data.get("requirements_lock_sha256")!=digest(lock_path): raise SystemExit("Python requirements lock digest mismatch")
    records=validate(wheel_dir,lock_path,None)
    if data.get("wheel_count")!=len(records) or data.get("wheels")!=records: raise SystemExit("Python wheelhouse manifest inventory mismatch")
    print(f"Python wheelhouse verified: {len(records)} exact hash-locked wheels")

def main():
    p=argparse.ArgumentParser()
    s=p.add_subparsers(dest="command",required=True)
    c=s.add_parser("capture"); c.add_argument("--lock",required=True); c.add_argument("--wheels",required=True); c.add_argument("--manifest",required=True)
    v=s.add_parser("verify"); v.add_argument("--lock",required=True); v.add_argument("--wheels",required=True); v.add_argument("--manifest",required=True)
    a=p.parse_args()
    if a.command=="capture":
        subprocess.run(["python3","-m","pip","download","--require-hashes","--only-binary=:all:","--no-deps","-r",a.lock,"-d",a.wheels],check=True)
        records=validate(Path(a.wheels),Path(a.lock),Path(a.manifest))
        print(f"Captured {len(records)} hash-locked wheels; not authoritative until signed snapshot publication")
    else:
        verify(Path(a.wheels),Path(a.lock),Path(a.manifest))

if __name__=="__main__": main()
