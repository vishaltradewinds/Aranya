"""Networkless, read-only worker qualification of committed synthetic packets."""
import copy
import hashlib
import json
import os
import re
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
    image_ref=run(compose+["images","-q","api"],check=True).stdout.decode().strip()
    require(re.fullmatch(r"(?:sha256:)?[0-9a-f]{12,64}",image_ref) is not None)
    image=run(["docker","image","inspect","--format","{{.Id}}",image_ref],check=True).stdout.decode().strip()
    require(re.fullmatch(r"sha256:[0-9a-f]{64}",image) is not None)
    container=run(compose+["ps","-q","api"],check=True).stdout.decode().strip()
    require(re.fullmatch(r"[0-9a-f]{12,64}",container) is not None)
    require(run(["docker","inspect","--format","{{.Image}}",container],check=True).stdout.decode().strip()==image)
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
    # Generate temporary synthetic key material in an isolated process. The
    # CI host provisions it to the signer and pins the public half separately
    # for the relying party. The original integrity worker stays keyless.
    keygen="""import json
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PrivateFormat,PublicFormat,NoEncryption
k=Ed25519PrivateKey.generate()
print(json.dumps({'private':k.private_bytes(Encoding.Raw,PrivateFormat.Raw,NoEncryption()).hex(),
                  'public':k.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()}))
"""
    signer="""import json,sys
from app.commercial_attestation import sign_documentary
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
d=json.load(sys.stdin)
print(json.dumps(sign_documentary(d['packet'],verifier_id='synthetic-verifier',key_id='fixture-key',
 challenge=d['challenge'],issued_at=200,expires_at=300,
 private_key=Ed25519PrivateKey.from_private_bytes(bytes.fromhex(d['private'])))))
"""
    relying="""import json,sys
from app.commercial_attestation import TrustPolicy,ExpectedBinding,verify_attestation
d=json.load(sys.stdin)
p=d['policy'];p['kinds']=tuple(p['kinds'])
try:
    result=verify_attestation(d['envelope'],policy=TrustPolicy(**p),
        expected=ExpectedBinding(**d['expected']),now=d['now'])
except ValueError:
    sys.exit(1)
print(json.dumps(result))
"""
    material=json.loads(run(base+["-c",keygen],check=True).stdout)
    require(set(material)=={"private","public"} and all(len(v)==64 for v in material.values()))
    signed_checks=0
    try:
        for packet in packets:
            challenge=os.urandom(32).hex()
            result=run(base+["-c",signer],input=encode({"packet":packet,
                "challenge":challenge,"private":material["private"]}),check=False)
            require(result.returncode==0 and len(result.stdout)<=10000)
            envelope=json.loads(result.stdout)
            policy={"verifier_id":"synthetic-verifier","key_id":"fixture-key",
                "public_key_hex":material["public"],"organization_id":packet["task"]["organization_id"],
                "kinds":[packet["kind"]],"valid_from":100,"valid_until":500,"revoked":False}
            expected={"kind":packet["kind"],"subject_id":packet["claim"]["id"],
                "organization_id":packet["task"]["organization_id"],
                "binding_digest":packet["receipt"]["outcome_digest" if packet["kind"]=="outcome" else "packet_digest"],
                "snapshot_digest":hashlib.sha256(encode(packet)).hexdigest(),"challenge":challenge}
            request={"envelope":envelope,"policy":policy,"expected":expected,"now":250}
            result=run(base+["-c",relying],input=encode(request),check=False)
            require(result.returncode==0 and len(result.stdout)<=4096)
            report=json.loads(result.stdout)
            require(report["state"]=="SIGNED_DOCUMENTARY_INTEGRITY_MATCH"
                and report["signature_verified"] is True
                and report["supplied_trust_policy_checked"] is True
                and report["report"]["snapshot_digest"]==expected["snapshot_digest"]
                and report["report"]["binding_digest"]==expected["binding_digest"]
                and not any(report[k] for k in ("nonce_consumed","independent_administration_verified",
                    "provenance_verified","historical_authority_verified","physical_outcome_verified",
                    "payable","production_authorized")))
            signed_checks+=1
            for bad in (
                {**request,"policy":{**policy,"revoked":True}},
                {**request,"expected":{**expected,"challenge":"0"*64}},
                {**request,"now":300},
                {**request,"envelope":{**envelope,"signature_hex":"0"*128}},
            ):
                rejected=run(base+["-c",relying],input=encode(bad),check=False)
                require(rejected.returncode==1 and not rejected.stdout)
                signed_checks+=1
    finally:
        # No persisted key material, logs or command-line key arguments.
        material.clear()
    print(json.dumps({"synthetic_signed_attestation_checks":signed_checks,
        "separate_signer_and_relying_processes":True,"relying_party_private_key_supplied":False,
        "ci_host_trusted_key_provisioning":True,"persistent_nonce_consumption":False,
        "production_authorized":False},sort_keys=True))
    # Qualify field arithmetic from a freshly committed measurement handover,
    # after the preceding receipt and signed-documentary snapshot checks.
    fixture=os.environ.get("ARANYA_COMMERCIAL_FIELD_FIXTURE_IMAGE")
    if fixture is None:
        field_command=compose+["exec","-T","api","python","-m","app.commercial_field_native_probe"]
    else:
        # HTTP fixture creation requires httpx; only the verifier workers
        # run in the exact scanned API image with networking disabled.
        require(os.environ.get("GITHUB_ACTIONS")=="true")
        require(re.fullmatch(r"sha256:[0-9a-f]{64}",fixture) is not None and fixture!=image)
        actual=run(["docker","image","inspect","--format","{{.Id}}",fixture],check=True).stdout.decode().strip()
        require(actual==fixture)
        require(run(["docker","inspect","--format","{{.Image}}",container],check=True).stdout.decode().strip()==image)
        require(all(os.environ.get(k) for k in ("DATABASE_URL","ARANYA_JWT_SECRET")))
        field_command=["docker","run","--rm","--network","container:"+container,"--read-only",
            "--tmpfs","/tmp:rw,nosuid,nodev,size=64m","--cap-drop","ALL","--security-opt","no-new-privileges",
            "-e","DATABASE_URL","-e","ARANYA_JWT_SECRET","-e","ARANYA_ENV=test",
            "-e","ARANYA_SIMULATION=true","-e","ARANYA_INTEGRATED_LAB=true","-e","ARANYA_ALLOW_CREATE_ALL=false",
            "--entrypoint","python",fixture,"-m","app.commercial_field_native_probe"]
    try:
        raw_field=run(field_command,check=True).stdout
    except subprocess.CalledProcessError as error:
        # Never echo raw fixture exceptions, SQL credentials or packet contents.
        raise RuntimeError("Field fixture preparation failed (exit "+str(error.returncode)+")") from None
    print(json.dumps({"field_preparation_separate_fixture":fixture is not None,
                      "field_fixture_image_id":fixture,"networkless_verifier_image_id":image,
                      "production_authorized":False},sort_keys=True))
    require(len(raw_field)<=16384)
    field=json.loads(raw_field)
    field_worker="""import json,sys
from app.commercial_field_criteria import evaluate_mass
from app.commercial_verify_worker import unique_pairs
try:
    doc=json.load(sys.stdin,object_pairs_hook=unique_pairs)
    if set(doc)!={'packet','criterion','expected_criteria_digest'}:
        raise ValueError('Invalid input')
    result=evaluate_mass(**doc)
    print(json.dumps(result,sort_keys=True))
except (ValueError,TypeError,KeyError):
    sys.exit(1)
"""
    def evaluate(doc,expected_state):
        response=run(base+["-c",field_worker],input=encode(doc),check=False)
        require(response.returncode==0 and len(response.stdout)<=4096)
        result=json.loads(response.stdout)
        require(result["state"]==expected_state and not any(result[k] for k in (
            "source_provenance_verified","observer_authority_verified","instrument_calibration_verified",
            "physical_outcome_verified","statutory_authorized","payable","production_authorized")))
        return result
    matched=evaluate(field,"SYNTHETIC_CRITERIA_MATCH")
    require([matched[k] for k in ("net_kg","uncertainty_kg","interval_low_kg","interval_high_kg")]==
            ["2.000","0.020","1.980","2.020"])
    field_checks=1
    for patch,reason in (
        ({"minimum_kg":"2.010"},"MEASURED_INTERVAL_OUTSIDE_CRITERION"),
        ({"max_uncertainty_kg":"0.010"},"UNCERTAINTY_EXCEEDS_CRITERION"),
        ({"measurement_id":"missing"},"BOUND_MEASUREMENT_UNAVAILABLE"),
        ({"window_start":151},"MEASUREMENT_SCHEMA_OR_BINDING_INVALID"),
    ):
        altered=copy.deepcopy(field)
        altered["criterion"].update(patch)
        altered["expected_criteria_digest"]=hashlib.sha256(encode(altered["criterion"])).hexdigest()
        require(reason in evaluate(altered,"HOLD")["reason_codes"])
        field_checks+=1
    for mutation in (
        lambda d:d["criterion"].update(maximum_kg="3"),
        lambda d:d["packet"]["evidence"][0].update(payload_b64="Zm9yZ2Vk"),
        lambda d:d["packet"]["receipt"].update(packet_digest="0"*64),
    ):
        altered=copy.deepcopy(field);mutation(altered)
        rejected=run(base+["-c",field_worker],input=encode(altered),check=False)
        require(rejected.returncode==1 and not rejected.stdout)
        field_checks+=1
    print(json.dumps({"committed_field_measurement_checks":field_checks,
        "restricted_handover_committed":True,"networkless_calculation":True,
        "trusted_fixture_criteria":True,"physical_calibration_verified":False,
        "physical_outcome_verified":False,"production_authorized":False},sort_keys=True))
    print(json.dumps({"isolated_commercial_verifier_checks":checks,"committed_packets":2,
        "network_disabled":True,"separate_uid":True,"read_only_filesystem":True,"credentials_supplied":False,
        "trusted_snapshot_assembly":True,"independent_administration":False,
        "physical_outcome_verified":False,"production_authorized":False},sort_keys=True))

if __name__=="__main__":
    main()
