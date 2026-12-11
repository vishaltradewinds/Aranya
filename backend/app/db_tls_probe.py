"""Native libpq TLS qualification against a separate disposable server."""
import ipaddress
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import psycopg

HOST='aranya-tls-probe'
DB='aranya_tls_fixture'

def main():
    from .db import RUNTIME
    if not (RUNTIME.integrated_lab and RUNTIME.environment=='test' and RUNTIME.simulation and os.getuid()==10001):
        raise RuntimeError('Disposable non-root lab required')
    raw=sys.stdin.buffer.read(32769)
    if len(raw)>32768:
        raise RuntimeError('Fixture input limit')
    config=json.loads(raw)
    if set(config)!={'password','ca','wrong_ca','ip'}:
        raise RuntimeError('Unexpected fixture input')
    ip=str(ipaddress.IPv4Address(config['ip']))
    password=config['password']
    if not isinstance(password,str) or len(password)!=48 or any(c not in '0123456789abcdef' for c in password):
        raise RuntimeError('Invalid fixture credential')
    with TemporaryDirectory(prefix='aranya-db-tls-') as temp:
        paths=[]
        for name in ('ca','wrong_ca'):
            pem=config[name]
            if not isinstance(pem,str) or len(pem)>8192 or not pem.startswith('-----BEGIN CERTIFICATE-----'):
                raise RuntimeError('Invalid fixture certificate')
            path=Path(temp)/(name+'.pem')
            path.write_text(pem);path.chmod(0o600);paths.append(str(path))
        opts=dict(host=HOST,hostaddr=ip,dbname=DB,user=DB,password=password,
                  sslmode='verify-full',sslrootcert=paths[0],gssencmode='disable',connect_timeout=5)
        with psycopg.connect(**opts) as c:
            row=c.execute("SELECT current_database(),current_user,ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()").fetchone()
            if row!=(DB,DB,True):
                raise RuntimeError('Expected verified fixture session')
        checks=0
        for updates,expected in (
            ({'sslrootcert':paths[1]},('certificate verify failed','certificate verification failed')),
            ({'host':'wrong-name.invalid'},('does not match','hostname mismatch')),
            ({'sslmode':'disable'},('pg_hba.conf','no encryption')),
        ):
            try:
                with psycopg.connect(**(opts|updates)):
                    pass
            except psycopg.OperationalError as exc:
                if not any(fragment in str(exc).lower() for fragment in expected):
                    raise RuntimeError('TLS fixture rejected for unexpected reason') from None
            else:
                raise RuntimeError('Unsafe database transport accepted')
            checks+=1
        print(json.dumps({'verified_tls_sessions':1,'negative_tls_checks':checks,
                          'synthetic':True,'production_database_changed':False}))

if __name__=='__main__':
    main()
