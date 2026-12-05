"""CI-host qualification of the existing verifier in a separate container.

Only synthetic committed packets enter the verifier. No Docker socket,
database URL, signing key, host mount or application network is supplied.
The host/daemon still owns the trust boundary; not production attestation.
"""
import hashlib
import json
import os
import subprocess

def require(value):
    if not value:
        raise RuntimeError('Isolated lifecycle verifier acceptance failed')

def encode(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()

def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()

def run(args,**kwargs):
    return subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=45,**kwargs)

def main():
    require(os.environ.get('COMPOSE_PROJECT_NAME')=='aranya-ci-lab')
    compose=['docker','compose','-f','compose.lab.yml']
    image=run(compose+['images','-q','api'],check=True).stdout.decode().strip()
    require(bool(image) and '\n' not in image)
    raw=run(compose+['exec','-T','api','python','-c',
        "import json; from app.db import engine,RUNTIME; from app.db_security_probe import require; "
        "from app.recovery_write_probe import committed_packets; "
        "require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test','Lab required'); "
        "print(json.dumps(committed_packets(engine)))"],check=True).stdout
    require(len(raw)<=163840)
    packets=json.loads(raw)
    require([p['stage'] for p in packets]==['opening','assignment','execution','closure','recovery'])
    base=['docker','run','--rm','-i','--network','none','--read-only','--user','10002:10002',
          '--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','32',
          '--memory','96m','--cpus','0.5','--entrypoint','python',image,'-I','-B']
    boundary="""import os,socket
assert os.getuid()==10002 and os.getgid()==10002
assert not any(k in os.environ for k in ('DATABASE_URL','ARANYA_JWT_SECRET','ARANYA_LAB_DB_PASSWORD','ARANYA_LAB_JWT_SECRET'))
assert not os.path.exists('/var/run/docker.sock')
assert not os.access('/app/app/lifecycle_verify_worker.py',os.W_OK)
assert not os.access('/app',os.W_OK)
assert set(os.listdir('/sys/class/net'))=={'lo'}
s=open('/proc/self/status').read()
assert 'CapEff:\\t0000000000000000' in s and 'NoNewPrivs:\\t1' in s
assert any(line.split()[1]=='/' and 'ro' in line.split()[3].split(',') for line in open('/proc/mounts'))
print('ISOLATION_OK')
"""
    result=run(base+['-c',boundary],check=False)
    require(result.returncode==0 and result.stdout.strip()==b'ISOLATION_OK')
    checks=1
    def invoke(packet):
        data=encode(packet)
        require(len(data)<=32768)
        return run(base+['/app/app/lifecycle_verify_worker.py'],input=data,check=False)
    for packet in packets:
        result=invoke(packet)
        expected=dict(state='VERIFIED_SYNTHETIC_CHAIN',stage=packet['stage'],
            row_sha256=digest(packet['row']),evidence_sha256=digest(packet),production_authorized=False)
        require(result.returncode==0 and len(result.stdout)<=1024 and json.loads(result.stdout)==expected)
        checks+=1
        for bad in ({**packet,'row':{**packet['row'],'source_digest':'0'*64}},
                    {**packet,'row':{**packet['row'],'simulated':False}},
                    {**packet,'review':{**packet['review'],'decision':'DISMISSED'}}):
            rejected=invoke(bad)
            require(rejected.returncode==1 and not rejected.stdout)
            checks+=1
    print(json.dumps(dict(isolated_container_verifier_checks=checks,network_disabled=True,
        separate_uid=True,read_only_filesystem=True,credentials_supplied=False,
        production_attestation=False,independently_administered=False),sort_keys=True))

if __name__=='__main__':
    main()
