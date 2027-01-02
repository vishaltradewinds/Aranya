#!/usr/bin/env python3
"""Capture the exact locked Wolfi APK closure using host Python and pinned APK tooling.

Python orchestrates capture on the runner; APK operations and Python wheel downloads
execute inside the immutable Wolfi tool image after installing the captured local APK closure.
"""
from __future__ import annotations
import argparse, hashlib, json, shutil, subprocess, tarfile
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
    p.add_argument("--lock",required=True); p.add_argument("--repository-lock",required=True); p.add_argument("--base-digest",required=True)
    p.add_argument("--architecture",required=True); p.add_argument("--repository-id",required=True)
    p.add_argument("--output",required=True); p.add_argument("--tool-image",required=True); p.add_argument("--python-wheel-lock",required=True)
    a=p.parse_args()
    repository_lock=json.loads(Path(a.repository_lock).read_text(encoding="utf-8"))
    if not isinstance(repository_lock,dict) or repository_lock.get("schema")!="aranya.wolfi-apk-repository-lock.v1" or repository_lock.get("approved") is not True:
        raise SystemExit("Repository snapshot lock is not explicitly approved; capture is blocked")
    approval=repository_lock.get("approval")
    if not isinstance(approval,dict) or not all(isinstance(approval.get(k),str) and approval[k].strip() for k in ("authority","reference","approved_at")):
        raise SystemExit("Repository snapshot lock lacks an attributable approval record")
    if repository_lock.get("repository_id")!=a.repository_id or repository_lock.get("architecture")!=a.architecture:
        raise SystemExit("Repository snapshot lock target mismatch")
    if repository_lock.get("base_image_digest")!=a.base_digest or repository_lock.get("tool_image_digest")!=a.tool_image:
        raise SystemExit("Repository snapshot lock image digest mismatch")
    if not a.base_digest.startswith("cgr.dev/chainguard/wolfi-base@sha256:") or len(a.base_digest.rsplit(":",1)[-1])!=64:
        raise SystemExit("An immutable approved Wolfi base digest is required")
    if a.architecture != "x86_64": raise SystemExit("The governed Python wheel lock currently supports x86_64 only")
    if not a.tool_image.startswith("cgr.dev/chainguard/wolfi-base@sha256:") or len(a.tool_image.rsplit(":",1)[-1])!=64: raise SystemExit("Immutable approved APK tool image digest required")
    root=Path(a.output).resolve()
    if root.exists() and any(root.iterdir()): raise SystemExit("Output directory must be empty")
    for d in ("packages","metadata","keys","wheels"): (root/d).mkdir(parents=True,exist_ok=True)
    lock={x.strip() for x in Path(a.lock).read_text().splitlines() if x.strip() and not x.lstrip().startswith("#")}
    if not lock: raise SystemExit("Empty package lock")
    cache=root/"apk-cache"; cache.mkdir()
    platform="linux/"+("amd64" if a.architecture=="x86_64" else "arm64")
    def apk_container(command):
        run(["docker","run","--rm","--platform",platform,
          "-v",f"{cache}:/var/cache/apk","-v",f"{root}:/snapshot",
          a.tool_image,"/bin/sh","-ec",command])
    def wheel_container():
        command='apk add --no-network --no-cache /snapshot/packages/*.apk && apk info -v | sort > /tmp/os-packages.actual && diff -u /tmp/os-packages.lock /tmp/os-packages.actual && pip_wheel="$(find /usr/share/python-wheels -maxdepth 1 -type f -name "pip-*.whl" -print -quit)" && test -n "$pip_wheel" && PYTHONPATH="$pip_wheel" python3.11 -m pip download --disable-pip-version-check --no-cache-dir --require-hashes --only-binary=:all: --no-deps -r /tmp/requirements.lock -d /snapshot/wheels'
        run(["docker","run","--rm","--platform",platform,
          "-v",f"{root}:/snapshot",
          "-v",f"{Path(a.lock).resolve()}:/tmp/os-packages.lock:ro",
          "-v",f"{Path(a.python_wheel_lock).resolve()}:/tmp/requirements.lock:ro",
          a.tool_image,"/bin/sh","-ec",command])
    apk_container("apk update && cp /etc/apk/repositories /snapshot/metadata/repositories.txt && cp -a /etc/apk/keys/. /snapshot/keys/")
    repos=root/"metadata"/"repositories.txt"
    repository_lines=repos.read_text().splitlines()
    if repository_lines!=repository_lock.get("repositories"): raise SystemExit("Repository list differs from approved repository snapshot lock")
    if hashlib.sha256(repos.read_bytes()).hexdigest()!=repository_lock.get("repository_config_sha256"): raise SystemExit("Repository configuration digest differs from approved lock")
    actual_key_hashes={x.name:sha(x) for x in sorted((root/"keys").iterdir()) if x.is_file()}
    if actual_key_hashes!=repository_lock.get("repository_keys_sha256"): raise SystemExit("Repository signing-key set differs from approved lock")
    indexes=sorted(cache.glob("APKINDEX*.tar.gz"))
    if not indexes: raise SystemExit("No cached repository APK indexes were produced")
    by_identity={}
    for index in indexes:
        if index.is_symlink() or not index.is_file(): raise SystemExit("Unsafe repository index entry")
        for row in fields_from_index(index):
            identity=f"{row['P']}-{row['V']}"
            previous=by_identity.get(identity)
            if previous is not None and previous != row:
                raise SystemExit(f"Conflicting repository metadata for exact package identity: {identity}")
            by_identity[identity]=row
    missing=sorted(lock-set(by_identity))
    if missing: raise SystemExit("Exact locked packages absent from all signed indexes: "+", ".join(missing))
    aggregate=root/"metadata"/"APKINDEXES.tar.gz"
    with tarfile.open(aggregate,"w:gz") as bundle:
        for index in indexes:
            bundle.add(index,arcname=index.name,recursive=False)
    index_hashes={x.name:sha(x) for x in indexes}
    if index_hashes!=repository_lock.get("index_files_sha256"): raise SystemExit("Repository index member digests differ from approved lock")
    specs=[f"{by_identity[x]['P']}={by_identity[x]['V']}" for x in sorted(lock)]
    spec_args=" ".join("'" + x.replace("'","'\\''") + "'" for x in specs)
    apk_container("apk fetch --recursive --output /snapshot/packages "+spec_args+" && "
      "set -- /snapshot/packages/*.apk && test -f \"$1\" && "
      "for package in \"$@\"; do apk verify \"$package\"; done")
    inventory=[]
    for package in sorted((root/"packages").glob("*.apk")):
        info=pkginfo(package)
        name,version,arch=(info.get(k) for k in ("pkgname","pkgver","arch"))
        if not name or not version or not arch: raise SystemExit(f"Incomplete APK metadata: {package.name}")
        inventory.append({"name":name,"version":version,"architecture":arch,"filename":package.name})
    actual={f"{x['name']}-{x['version']}" for x in inventory}
    if actual!=lock: raise SystemExit("Fetched recursive APK closure differs from exact lock; refusing snapshot")
    if any(x["architecture"]!=a.architecture for x in inventory): raise SystemExit("Fetched package architecture mismatch")
    repos=root/"metadata"/"repositories.txt"
    if not repos.is_file(): raise SystemExit("Repository configuration unavailable")
    if not any((root/"keys").iterdir()): raise SystemExit("No repository signing keys captured")
    apk_version=subprocess.check_output(["docker","run","--rm","--platform",platform,a.tool_image,"apk","--version"],text=True).strip()
    if apk_version!=repository_lock.get("apk_version"): raise SystemExit("APK tooling version differs from approved repository lock")
    shutil.rmtree(cache)
    shutil.copyfile(a.repository_lock,root/"metadata"/"repository-lock.json")
    fetch_receipt={
      "verification_boundary":"apk-verify-exit-zero-with-system-trust-store",
      "repository_index_update_boundary":"apk-update-exit-zero-with-pinned-image-trust-store",
      "repository_index_update_command":"apk update using the pinned image repository trust store",
      "command":"apk verify on every fetched APK archive using the pinned image trusted-key directory",
      "fetch_command":"apk fetch --recursive with exact locked package specifications",
      "verified_package_filenames":sorted(x["filename"] for x in inventory),
      "apk_version":apk_version,
      "repository_index_sha256":sha(root/"metadata"/"APKINDEXES.tar.gz"),
      "package_count":len(inventory),
      "package_filenames":sorted(x["filename"] for x in inventory),
      "repository_keys_sha256":{x.name:sha(x) for x in sorted((root/"keys").iterdir()) if x.is_file()},
      "capture_is_authoritative":False
    }
    (root/"metadata"/"package-fetch-verification.json").write_text(json.dumps(fetch_receipt,sort_keys=True,indent=2)+"\n")
    metadata={
      "repository_id":a.repository_id,"base_image_digest":a.base_digest,
      "architecture":a.architecture,"repositories":repos.read_text().splitlines(),
      "tool_image_digest":a.tool_image,"apk_version":apk_version,
      "index_archive":"APKINDEXES.tar.gz","index_files":[x.name for x in indexes],"index_files_sha256":index_hashes,"index_sha256":sha(root/"metadata"/"APKINDEXES.tar.gz"),
      "repository_config_sha256":hashlib.sha256(repos.read_bytes()).hexdigest(),
      "package_count":len(inventory),"capture_is_authoritative":False
    }
    (root/"metadata"/"repository-metadata.json").write_text(json.dumps(metadata,sort_keys=True,indent=2)+"\n")
    (root/"package-inventory.json").write_text(json.dumps({"packages":inventory},sort_keys=True,indent=2)+"\n")
    wheel_container()
    run(["python3","infra/qualification/python_wheelhouse.py","capture",
      "--lock",a.python_wheel_lock,"--wheels",str(root/"wheels"),
      "--manifest",str(root/"metadata"/"python-wheelhouse-manifest.json")])
    run(["python3","infra/qualification/wolfi_apk_snapshot.py","create",
      "--input",str(root),"--output",str(root/"manifest.json"),"--lock",a.lock,
      "--base-digest",a.base_digest,"--architecture",a.architecture,
      "--repository-id",a.repository_id,"--python-wheel-lock",a.python_wheel_lock])
    print(f"Captured candidate bundle at {root}; not published or authorized")

if __name__=="__main__": main()
