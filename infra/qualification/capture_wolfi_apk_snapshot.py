#!/usr/bin/env python3
"""Capture the exact locked Wolfi APK closure inside the pinned Wolfi base.

This is a manually invoked qualification producer, not a publisher. It resolves
only exact package versions present in the committed lock and fails closed if
the captured APK bytes do not equal that lock.
"""
from __future__ import annotations
import argparse, hashlib, json, shutil, subprocess, sys, tarfile
from pathlib import Path

def run(args):
    subprocess.run(args, check=True)

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""): h.update(block)
    return h.hexdigest()

def fields_from_index(index):
    with tarfile.open(index, "r:gz") as archive:
        members=[m for m in archive.getmembers() if m.name.endswith("APKINDEX")]
        if len(members)!=1: raise SystemExit(f"Expected one APKINDEX member in {index.name}")
        raw=archive.extractfile(members[0]).read().decode("utf-8")
    rows=[]
    for stanza in raw.split("\n\n"):
        row={}
        for line in stanza.splitlines():
            if len(line)>2 and line[1]==":": row[line[0]]=line[2:]
        if row.get("P") and row.get("V") and row.get("A"):
            rows.append(row)
    return rows

def pkginfo(path):
    with tarfile.open(path, "r:*") as archive:
        member=next((m for m in archive.getmembers() if m.name.lstrip("./")==".PKGINFO"),None)
        if member is None: raise SystemExit(f"Missing .PKGINFO in {path.name}")
        raw=archive.extractfile(member).read().decode("utf-8")
    out={}
    for line in raw.splitlines():
        if " = " in line:
            k,v=line.split(" = ",1); out[k]=v
    return out

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--lock",required=True); p.add_argument("--base-digest",required=True)
    p.add_argument("--architecture",required=True); p.add_argument("--repository-id",required=True)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    if not a.base_digest.startswith("cgr.dev/chainguard/wolfi-base@sha256:") or len(a.base_digest.rsplit(":",1)[-1])!=64:
        raise SystemExit("An immutable approved Wolfi base digest is required")
    if a.architecture not in ("x86_64","aarch64"): raise SystemExit("Unsupported architecture")
    root=Path(a.output).resolve()
    if root.exists() and any(root.iterdir()): raise SystemExit("Output directory must be empty")
    for d in ("packages","metadata","keys"): (root/d).mkdir(parents=True,exist_ok=True)
    lock={x.strip() for x in Path(a.lock).read_text().splitlines() if x.strip() and not x.lstrip().startswith("#")}
    if not lock: raise SystemExit("Empty package lock")
    run(["apk","update"])
    indexes=sorted(Path("/var/cache/apk").glob("APKINDEX*.tar.gz"))
    if len(indexes)!=1: raise SystemExit(f"Expected exactly one cached repository index; found {len(indexes)}")
    index=indexes[0]
    rows=fields_from_index(index)
    by_identity={f"{r['P']}-{r['V']}":r for r in rows}
    missing=sorted(lock-set(by_identity))
    if missing: raise SystemExit("Exact locked packages absent from signed index: "+", ".join(missing))
    specs=[f"{by_identity[x]['P']}={by_identity[x]['V']}" for x in sorted(lock)]
    run(["apk","fetch","--recursive","--output",str(root/"packages"),*specs])
    inventory=[]
    for package in sorted((root/"packages").glob("*.apk")):
        info=pkginfo(package)
        name,version,arch=(info.get(k) for k in ("pkgname","pkgver","arch"))
        if not name or not version or not arch: raise SystemExit(f"Incomplete APK metadata: {package.name}")
        inventory.append({"name":name,"version":version,"architecture":arch,"filename":package.name})
    # Independently verify every fetched APK archive against the pinned image trust store.
    for package in sorted((root/"packages").glob("*.apk")):
        run(["apk","verify",str(package)])
    actual={f"{x['name']}-{x['version']}" for x in inventory}
    if actual!=lock: raise SystemExit("Fetched recursive APK closure differs from exact lock; refusing snapshot")
    if any(x["architecture"]!=a.architecture for x in inventory): raise SystemExit("Fetched package architecture mismatch")
    shutil.copy2(index,root/"metadata"/"APKINDEX.tar.gz")
    repos=Path("/etc/apk/repositories")
    if not repos.is_file(): raise SystemExit("Repository configuration unavailable")
    keys=Path("/etc/apk/keys")
    if not keys.is_dir(): raise SystemExit("Repository signing keys unavailable")
    for key in keys.iterdir():
        if key.is_file() and not key.is_symlink(): shutil.copy2(key,root/"keys"/key.name)
    if not any((root/"keys").iterdir()): raise SystemExit("No repository signing keys captured")
    fetch_receipt={
      "verification_boundary":"apk-verify-exit-zero-with-system-trust-store",
      "command":"apk verify on every fetched APK archive using the pinned image trusted-key directory",
      "fetch_command":"apk fetch --recursive with exact locked package specifications",
      "verified_package_filenames":sorted(x["filename"] for x in inventory),
      "apk_version":subprocess.check_output(["apk","--version"],text=True).strip(),
      "repository_index_sha256":sha(root/"metadata"/"APKINDEX.tar.gz"),
      "package_count":len(inventory),
      "package_filenames":sorted(x["filename"] for x in inventory),
      "repository_keys_sha256":{x.name:sha(x) for x in sorted((root/"keys").iterdir()) if x.is_file()},
      "capture_is_authoritative":False
    }
    (root/"metadata"/"package-fetch-verification.json").write_text(json.dumps(fetch_receipt,sort_keys=True,indent=2)+"\n")
    metadata={
      "repository_id":a.repository_id,"base_image_digest":a.base_digest,
      "architecture":a.architecture,"repositories":repos.read_text().splitlines(),
      "apk_version":subprocess.check_output(["apk","--version"],text=True).strip(),
      "index_file":"APKINDEX.tar.gz","index_sha256":sha(root/"metadata"/"APKINDEX.tar.gz"),
      "repository_config_sha256":hashlib.sha256(repos.read_bytes()).hexdigest(),
      "package_count":len(inventory),"capture_is_authoritative":False
    }
    (root/"metadata"/"repository-metadata.json").write_text(json.dumps(metadata,sort_keys=True,indent=2)+"\n")
    (root/"package-inventory.json").write_text(json.dumps({"packages":inventory},sort_keys=True,indent=2)+"\n")
    run([sys.executable,"infra/qualification/wolfi_apk_snapshot.py","create",
      "--input",str(root),"--output",str(root/"manifest.json"),"--lock",a.lock,
      "--base-digest",a.base_digest,"--architecture",a.architecture,
      "--repository-id",a.repository_id])
    print(f"Captured candidate bundle at {root}; not published or authorized")

if __name__=="__main__": main()
