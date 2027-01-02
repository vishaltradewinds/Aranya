#!/usr/bin/env python3
"""Create/verify a deterministic Wolfi APK and Python wheel snapshot manifest."""
from __future__ import annotations
import argparse, hashlib, json, re, tarfile
from pathlib import Path
from python_wheelhouse import verify as verify_python_wheelhouse

SCHEMA = "aranya.wolfi-apk-snapshot.v3"
HEX = re.compile(r"^[0-9a-f]{64}$")
BASE = re.compile(r"^cgr\.dev/chainguard/wolfi-base@sha256:[0-9a-f]{64}$")

def sha(path: Path) -> str:
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()

def fail(message: str) -> None:
    raise SystemExit(message)

def read_json(path: Path):
    try: return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e: fail(f"Invalid JSON input {path}: {e}")

def lock_entries(path: Path) -> set[str]:
    return {line.strip() for line in path.read_text().splitlines() if line.strip() and not line.lstrip().startswith("#")}

def validate_fetch_receipt(root: Path, records, metadata, keys, architecture: str, base_digest: str) -> None:
    receipt=read_json(root/"metadata"/"package-fetch-verification.json")
    if not isinstance(receipt,dict): fail("Invalid package-fetch verification receipt")
    if receipt.get("verification_boundary") != "apk-verify-exit-zero-with-system-trust-store": fail("Missing package-fetch verification boundary")
    if receipt.get("repository_index_update_boundary") != "apk-update-exit-zero-with-pinned-image-trust-store": fail("Missing repository index update boundary")
    if receipt.get("repository_index_update_command") != "apk update using the pinned image repository trust store": fail("Unexpected repository index update command")
    if receipt.get("capture_is_authoritative") is not False: fail("Unsafe capture authority flag")
    if not isinstance(receipt.get("apk_version"),str) or not receipt["apk_version"].strip(): fail("Missing APK tooling version in fetch receipt")
    if receipt.get("package_count") != len(records): fail("Package-fetch receipt count mismatch")
    if receipt.get("repository_index_sha256") != metadata.get("APKINDEXES.tar.gz"): fail("Fetch receipt index digest mismatch")
    if set(receipt.get("package_filenames",[])) != {r["filename"] for r in records}: fail("Fetch receipt package list mismatch")
    if set(receipt.get("verified_package_filenames",[])) != {r["filename"] for r in records}: fail("APK signature-verification inventory mismatch")
    if receipt.get("command") != "apk verify on every fetched APK archive using the pinned image trusted-key directory": fail("Unexpected APK signature-verification command")
    if receipt.get("fetch_command") != "apk fetch --recursive with exact locked package specifications": fail("Unexpected APK fetch command")
    expected_keys={k["filename"]:k["sha256"] for k in keys}
    if receipt.get("repository_keys_sha256") != expected_keys: fail("Fetch receipt repository-key digest mismatch")
    repository_lock=read_json(root/"metadata"/"repository-lock.json")
    if not isinstance(repository_lock,dict) or repository_lock.get("schema")!="aranya.wolfi-apk-repository-lock.v1" or repository_lock.get("approved") is not True: fail("Snapshot lacks an approved repository-state lock")
    approval=repository_lock.get("approval")
    if not isinstance(approval,dict) or not all(isinstance(approval.get(k),str) and approval[k].strip() for k in ("authority","reference","approved_at")): fail("Repository lock approval record is incomplete")
    repository=read_json(root/"metadata"/"repository-metadata.json")
    if not isinstance(repository,dict): fail("Invalid repository metadata")
    if repository.get("capture_is_authoritative") is not False: fail("Unsafe repository metadata authority flag")
    if repository.get("architecture") != architecture or repository.get("base_image_digest") != base_digest: fail("Repository metadata target mismatch")
    if repository_lock.get("repository_id") != repository.get("repository_id") or repository_lock.get("architecture") != architecture: fail("Approved repository lock target mismatch")
    if repository_lock.get("base_image_digest") != base_digest or repository_lock.get("tool_image_digest") != repository.get("tool_image_digest"): fail("Approved repository lock image mismatch")
    if repository_lock.get("apk_version") != repository.get("apk_version"): fail("APK tool version differs from approved repository lock")
    if repository_lock.get("repositories") != repository.get("repositories"): fail("Repository list differs from approved repository lock")
    if repository_lock.get("repository_config_sha256") != repository.get("repository_config_sha256"): fail("Repository config differs from approved repository lock")
    if repository_lock.get("index_files_sha256") != repository.get("index_files_sha256"): fail("Repository index member digests differ from approved repository lock")
    if repository_lock.get("repository_keys_sha256") != {k["filename"]:k["sha256"] for k in keys}: fail("Repository signing keys differ from approved repository lock")
    if repository.get("tool_image_digest") != base_digest: fail("APK tool image digest mismatch")
    if repository.get("index_sha256") != metadata.get("APKINDEXES.tar.gz"): fail("Repository metadata index digest mismatch")
    if repository.get("package_count") != len(records): fail("Repository metadata package count mismatch")
    if repository.get("apk_version") != receipt.get("apk_version"): fail("APK tooling version mismatch between receipts")
    if not isinstance(repository.get("repositories"),list) or not repository["repositories"]: fail("Missing captured repository configuration")
    if not isinstance(repository.get("repository_config_sha256"),str) or not HEX.fullmatch(repository["repository_config_sha256"]): fail("Invalid repository configuration digest")
    if repository.get("repository_config_sha256") != metadata.get("repositories.txt"): fail("Repository configuration byte digest mismatch")
    index_files=repository.get("index_files")
    if not isinstance(index_files,list) or not index_files or any(not isinstance(x,str) or not x or "/" in x or chr(92) in x for x in index_files) or len(index_files)!=len(set(index_files)): fail("Invalid repository index inventory")
    try:
        with tarfile.open(root/"metadata"/"APKINDEXES.tar.gz","r:gz") as bundle:
            members=bundle.getmembers()
            if any(not m.isfile() or m.name.startswith("/") or ".." in Path(m.name).parts for m in members): fail("Unsafe repository index archive member")
            if {m.name for m in members} != set(index_files): fail("Repository index archive inventory mismatch")
            member_hashes={m.name:hashlib.sha256(bundle.extractfile(m).read()).hexdigest() for m in members}
            if member_hashes != repository.get("index_files_sha256"): fail("Repository index member byte digest mismatch")
    except (OSError,tarfile.TarError) as e:
        fail(f"Invalid repository index archive: {e}")

def create(args):
    root=Path(args.input).resolve()
    inventory=read_json(root/"package-inventory.json")
    if not isinstance(inventory,dict) or not isinstance(inventory.get("packages"),list) or not inventory["packages"]:
        fail("package-inventory.json must contain a non-empty packages array")
    if not BASE.fullmatch(args.base_digest): fail("Expected immutable Wolfi base digest")
    if args.architecture not in ("x86_64","aarch64"): fail("Unsupported architecture")
    lock=lock_entries(Path(args.lock))
    records=[]; seen=set()
    for item in inventory["packages"]:
        if not isinstance(item,dict): fail("Invalid package record")
        name,version,arch,filename=(item.get(k) for k in ("name","version","architecture","filename"))
        if not all(isinstance(x,str) and x.strip() for x in (name,version,arch,filename)): fail("Incomplete package identity")
        if arch != args.architecture or "/" in filename or "\\" in filename: fail("Wrong architecture or unsafe package filename")
        identity=f"{name}-{version}"
        if identity in seen: fail("Duplicate package identity")
        seen.add(identity)
        package=(root/"packages"/filename).resolve()
        if root/"packages" not in package.parents or not package.is_file() or package.is_symlink(): fail("Missing/unsafe APK input")
        records.append(dict(name=name,version=version,architecture=arch,filename=filename,sha256=sha(package)))
    actual={f"{r['name']}-{r['version']}" for r in records}
    if actual != lock: fail("Snapshot package inventory differs from the governed lock")
    verify_python_wheelhouse(root/"wheels",Path(args.python_wheel_lock),root/"metadata"/"python-wheelhouse-manifest.json")
    metadata={}
    for name in ("APKINDEXES.tar.gz","repositories.txt","repository-metadata.json","package-fetch-verification.json","repository-lock.json","python-wheelhouse-manifest.json"):
        p=root/"metadata"/name
        if not p.is_file() or p.is_symlink(): fail(f"Missing repository metadata: {name}")
        metadata[name]=sha(p)
    keys=[]
    keydir=root/"keys"
    if not keydir.is_dir(): fail("Missing repository signing keys")
    for p in sorted(keydir.iterdir()):
        if p.is_file() and not p.is_symlink():
            keys.append(dict(filename=p.name,sha256=sha(p)))
    if not keys: fail("No repository signing keys captured")
    validate_fetch_receipt(root,records,metadata,keys,args.architecture,args.base_digest)
    manifest=dict(schema=SCHEMA,repository_id=args.repository_id,architecture=args.architecture,
      base_image_digest=args.base_digest,metadata=metadata,repository_keys=keys,packages=sorted(records,key=lambda x:(x["name"],x["version"])),
      package_count=len(records),production_authorized=False,release_authorized=False)
    out=Path(args.output); out.write_text(json.dumps(manifest,sort_keys=True,separators=(",",":"))+"\n",encoding="utf-8")
    print(f"Manifest created: {out}; packages={len(records)}; not signed or published")

def verify(args):
    root=Path(args.input).resolve(); manifest=read_json(root/"manifest.json")
    if manifest.get("schema") != SCHEMA: fail("Unsupported snapshot schema")
    if manifest.get("production_authorized") is not False or manifest.get("release_authorized") is not False: fail("Unsafe authority flags")
    if not BASE.fullmatch(str(manifest.get("base_image_digest",""))): fail("Invalid base image digest")
    if manifest.get("architecture") not in ("x86_64","aarch64"): fail("Invalid architecture")
    lock=lock_entries(Path(args.lock)); records=manifest.get("packages")
    if not isinstance(records,list) or not records: fail("Empty package closure")
    identities=set()
    listed_packages=set()
    for r in records:
        if not isinstance(r,dict): fail("Invalid package record")
        name,version,arch,filename,digest=(r.get(k) for k in ("name","version","architecture","filename","sha256"))
        if not all(isinstance(x,str) and x for x in (name,version,arch,filename)) or not isinstance(digest,str) or not HEX.fullmatch(digest): fail("Incomplete package record")
        if arch != manifest["architecture"] or "/" in filename or "\\" in filename: fail("Package architecture/path mismatch")
        identity=f"{name}-{version}"
        if identity in identities: fail("Duplicate package identity")
        identities.add(identity)
        listed_packages.add(filename)
        p=(root/"packages"/filename).resolve()
        if root/"packages" not in p.parents or not p.is_file() or p.is_symlink() or sha(p)!=digest: fail(f"APK byte digest mismatch: {filename}")
    if identities != lock: fail("Manifest package closure differs from governed lock")
    package_dir=root/"packages"
    if not package_dir.is_dir() or any(x.is_symlink() or not x.is_file() for x in package_dir.iterdir()): fail("Unsafe package directory entry")
    if {x.name for x in package_dir.iterdir()} != listed_packages: fail("Unmanifested or missing package files")
    verify_python_wheelhouse(root/"wheels",Path(args.python_wheel_lock),root/"metadata"/"python-wheelhouse-manifest.json")
    metadata=manifest.get("metadata")
    if not isinstance(metadata,dict) or set(metadata)!={"APKINDEXES.tar.gz","repositories.txt","repository-metadata.json","package-fetch-verification.json","repository-lock.json","python-wheelhouse-manifest.json"}: fail("Incomplete repository metadata set")
    for name,digest in metadata.items():
        if name not in ("APKINDEXES.tar.gz","repositories.txt","repository-metadata.json","package-fetch-verification.json","repository-lock.json","python-wheelhouse-manifest.json") or not HEX.fullmatch(str(digest)): fail("Invalid metadata record")
        p=root/"metadata"/name
        if not p.is_file() or p.is_symlink() or sha(p)!=digest: fail(f"Repository metadata mismatch: {name}")
    keys=manifest.get("repository_keys")
    if not isinstance(keys,list) or not keys: fail("No trusted repository keys")
    seen_keys=set()
    for key in keys:
        filename=key.get("filename") if isinstance(key,dict) else None
        digest=key.get("sha256") if isinstance(key,dict) else None
        if not isinstance(filename,str) or not filename or "/" in filename or "\\" in filename or filename in seen_keys or not isinstance(digest,str) or not HEX.fullmatch(digest): fail("Invalid repository key record")
        seen_keys.add(filename)
        p=root/"keys"/filename
        if not p.is_file() or p.is_symlink() or sha(p)!=digest: fail("Repository key fingerprint mismatch")
    key_dir=root/"keys"
    if not key_dir.is_dir() or any(x.is_symlink() or not x.is_file() for x in key_dir.iterdir()): fail("Unsafe key directory entry")
    if {x.name for x in key_dir.iterdir()} != seen_keys: fail("Unmanifested or missing repository key files")
    validate_fetch_receipt(root,records,metadata,keys,manifest["architecture"],manifest["base_image_digest"])
    repository=read_json(root/"metadata"/"repository-metadata.json")
    if manifest.get("repository_id") != repository.get("repository_id"): fail("Manifest repository identifier mismatch")
    metadata_dir=root/"metadata"
    expected_metadata=set(metadata)
    if not metadata_dir.is_dir() or any(x.is_symlink() or not x.is_file() for x in metadata_dir.iterdir()) or {x.name for x in metadata_dir.iterdir()} != expected_metadata: fail("Unmanifested or missing repository metadata files")
    print(f"Snapshot verified structurally: {len(records)} APKs; signature identity must be verified separately")
    
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="command",required=True)
    c=sub.add_parser("create"); c.add_argument("--input",required=True); c.add_argument("--output",required=True); c.add_argument("--lock",required=True); c.add_argument("--base-digest",required=True); c.add_argument("--architecture",required=True); c.add_argument("--repository-id",required=True); c.add_argument("--python-wheel-lock",required=True); c.set_defaults(func=create)
    v=sub.add_parser("verify"); v.add_argument("--input",required=True); v.add_argument("--lock",required=True); v.add_argument("--python-wheel-lock",required=True); v.set_defaults(func=verify)
    a=parser.parse_args()
    try: a.func(a)
    except (OSError,ValueError) as e: fail(str(e))
