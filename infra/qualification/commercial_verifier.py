"""Networkless, read-only worker qualification of committed synthetic packets."""
import copy
import hashlib
import json
import os
import subprocess

def require(ok):
    if not ok:
        raise RuntimeError("Isolated commercial verifier acceptance failed")

def encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()

def run(args,**kwargs):
    return subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=60,**kwargs)

def main():
    require(os.environ.get("COMPOSE_PROJECT_NAME")=="aranya-ci-lab")
    compose=["docker","compose","-f","compose.lab.yml"]
    image=run(compose+["images","-q","api"],check=True).stdout.decode().strip()
    require(bool(image) and "\n" not in image)
    raw=run(compose+["exec","-T","api","python","-m","app.commercial_verifier_snapshot"],check=True).stdout
    require(len(raw)<=24*1024*1024)
    packets=json.loads(raw)
    require([p["kind"] for p in packets]==["outcome","handover"])
    base=["docker","run","--rm","-i","--network","none","--read-only","--user","10002:10002",
          "--cap-drop","ALL","--security-opt","no-new-privileges","--pids-limit","32",
          "--memory","128m","--cpus","0.5","--entrypoint","python",image,"-I","-B"]
    boundary="""import os
assert os.getuid()==10002 and os.getgid()==10002
assert not any(k in os.environ for k in ('DATABASE_URL','ARANYA_JWT_SECRET','ARANYA_LAB_DB_PASSWORD','ARANYA_LAB_JWT_SECRET'))
assert not any(k.startswith('ARANYA_LAB_') for k in os.environ)
assert not os.path.exists('/var/run/docker.sock')
assert not os.access('/app/app/commercial_verify_worker.py',os.W_OK)
assert not os.access('/app',os.W_OK)
assert set(os.listdir('/sys/class/net'))=={'lo'}
s=open('/proc/self/status').read()
assert 'CapEff:\t0000000000000000' in s and 'NoNewPrivs:\t1' in s
assert any(line.split()[1]=='/' and 'ro' in line.split()[3].split(',') for line in open('/proc/mounts'))
print('ISOLATION_OK')
"""
    result=run(base+["-c",boundary],check=False)
    require(result.returncode==0 and result.stdout.strip()==b"ISOLATION_OK")
    checks=1
    def invoke(data):
        return run(base+["/app/app/commercial_verify_worker.py"],input=data,check=False)
    for packet in packets:
        data=encode(packet)
        result=invoke(data)
        expected=packet["receipt"]["outcome_digest" if packet["kind"]=="outcome" else "packet_digest"]
        require(result.returncode==0 and len(result.stdout)<=2048)
        report=json.loads(result.stdout)
        require(report=={"state":"DOCUMENTARY_INTEGRITY_MATCH","kind":packet["kind"],
            "subject_id":packet["claim"]["id"],"evidence_count":len(packet["evidence"]),
            "binding_digest":expected,"snapshot_digest":hashlib.sha256(data).hexdigest(),
            "provenance_verified":False,"historical_authority_verified":False,
            "physical_outcome_verified":False,"payable":False,"production_authorized":False})
        checks+=1
        variants=[]
        for mutate in (
            lambda p:p.update(synthetic=False),
            lambda p:p["evidence"][-1].update(payload_b64="Zm9yZ2Vk"),
            lambda p:p["evidence"][-1]["registry"].update(content_hash="0"*64),
            lambda p:p["manifest"].update(owner_id="forged"),
            lambda p:p["task"].update(state="COMPLETED"),
            lambda p:p["claim"].update(notes="substituted terms"),
            lambda p:p["receipt"].update(**{("outcome_digest" if p["kind"]=="outcome" else "packet_digest"):"0"*64}),
            lambda p:p["receipt"].update(**{("reviewer_id" if p["kind"]=="outcome" else "recipient_id"):p["task"]["owner_id"]}),
        ):
            bad=copy.deepcopy(packet);mutate(bad);variants.append(encode(bad))
        variants.append(data[:-1]+b',"synthetic":true}')
        for variant in variants:
            rejected=invoke(variant)
            require(rejected.returncode==1 and not rejected.stdout)
            checks+=1
    print(json.dumps({"isolated_commercial_verifier_checks":checks,"committed_packets":2,
        "network_disabled":True,"separate_uid":True,"read_only_filesystem":True,"credentials_supplied":False,
        "trusted_snapshot_assembly":True,"independent_administration":False,
        "physical_outcome_verified":False,"production_authorized":False},sort_keys=True))

if __name__=="__main__":
    main()
