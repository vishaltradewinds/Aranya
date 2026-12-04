"""Verify an exact Debian package payload and Distroless package inventory.

Qualification only; refuse dependency changes, missing package metadata,
unowned library changes, and inconsistent file checksums.
"""
import hashlib
import json
import sys
import tarfile
from email.parser import Parser
from pathlib import Path, PurePosixPath

PACKAGE = 'libssl3t64'
OLD = '3.5.9-1~deb13u1'
NEW = '3.5.10-1~deb13u1'
STATUS = 'var/lib/dpkg/status.d/'
LIBRARIES = {'usr/lib/x86_64-linux-gnu/libssl.so.3',
             'usr/lib/x86_64-linux-gnu/libcrypto.so.3'}

def require(value, message):
    if not value:
        raise RuntimeError(message)

def normalized(path):
    p = PurePosixPath(path)
    require(not p.is_absolute() and '..' not in p.parts, 'Unsafe package path')
    return str(p)

def sums(raw):
    out = {}
    for line in raw.decode('utf-8').splitlines():
        digest, name = line.split(None, 1)
        name = normalized(name)
        require(len(digest)==32 and all(c in '0123456789abcdef' for c in digest)
                and name not in out, 'Invalid package file inventory')
        out[name] = digest
    require(LIBRARIES <= out.keys(), 'OpenSSL library inventory incomplete')
    return out

def read_member(archive, name):
    member = archive.getmember(name)
    require(member.isfile(), 'Expected regular file: '+name)
    with archive.extractfile(member) as f:
        return f.read()

def control(raw):
    return Parser().parsestr(raw.decode('utf-8'))

def fields_equal(old, new):
    for name in ('Package','Architecture','Depends','Pre-Depends','Breaks',
                 'Conflicts','Replaces','Provides'):
        require(old.get(name)==new.get(name), 'Package contract changed: '+name)
    require(old['Package']==new['Package']==PACKAGE and old['Architecture']==new['Architecture']=='amd64'
            and old['Version']==OLD and new['Version']==NEW, 'Unexpected package identity')

def verify_source(original, overlay):
    metadata = overlay / STATUS
    raw = (metadata / PACKAGE).read_bytes()
    checks = (metadata / (PACKAGE+'.md5sums')).read_bytes()
    new = control(raw)
    wanted = sums(checks)
    with tarfile.open(original,'r:') as archive:
        old = control(read_member(archive,STATUS+PACKAGE))
        # Record exact control differences and installed package inventory before
        # enforcing the unchanged-contract gate. Never infer compatibility from
        # a version bump or silently discard Debian Breaks relationships.
        fields=('Package','Architecture','Version','Depends','Pre-Depends',
                'Breaks','Conflicts','Replaces','Provides')
        changes={name:{'old':old.get(name),'new':new.get(name)}
                 for name in fields if old.get(name)!=new.get(name)}
        inventory=[]
        for member in archive.getmembers():
            if (member.isfile() and member.name.startswith(STATUS)
                and not member.name.endswith('.md5sums')):
                record=control(read_member(archive,member.name))
                if record.get('Package') and record.get('Version'):
                    inventory.append(dict(package=record['Package'],version=record['Version'],
                        architecture=record.get('Architecture'),provides=record.get('Provides')))
        print('OPENSSL_CONTRACT_DIAGNOSTIC '+json.dumps(dict(changes=changes,
              installed=sorted(inventory,key=lambda x:(x['package'],x['version'])),
              diagnostic_only=True),sort_keys=True),file=sys.stderr,flush=True)
        fields_equal(old,new)
        previous = sums(read_member(archive,STATUS+PACKAGE+'.md5sums'))
        require(previous.keys() <= wanted.keys(), 'Package removes existing paths; needs full rebuild')
        names = set(archive.getnames())
        require(LIBRARIES <= names, 'Original libraries missing')
        # Distroless can omit documentation. Verify every old file that is
        # present, and forbid overwriting a path not attributed to this package.
        for name,digest in previous.items():
            if name in names:
                require(hashlib.md5(read_member(archive,name)).hexdigest()==digest,
                        'Original package payload mismatch: '+name)
        allowed = set(wanted)|{STATUS+PACKAGE,STATUS+PACKAGE+'.md5sums'}
        for path in overlay.rglob('*'):
            if path.is_dir() and not path.is_symlink():
                continue
            name = str(path.relative_to(overlay))
            require(name in allowed, 'Unexpected overlay path: '+name)
            require(path.is_file() and not path.is_symlink(), 'Non-regular overlay payload: '+name)
            if name in wanted:
                require(hashlib.md5(path.read_bytes()).hexdigest()==wanted[name],
                        'New package checksum mismatch: '+name)
                require(name not in names or name in previous, 'Overlay collides with another file: '+name)
        for name in wanted:
            path=overlay/name
            require(path.is_file() and not path.is_symlink(), 'Missing new package file: '+name)
        require(all(previous[name]!=wanted[name] for name in LIBRARIES),
                'Expected both OpenSSL libraries to change')
    return dict(package=PACKAGE,old=OLD,new=NEW,verified_payload_files=len(wanted),
                dependency_contract_unchanged=True,diagnostic_only=True)

def verify_candidate(candidate,overlay):
    metadata=overlay/STATUS
    wanted=sums((metadata/(PACKAGE+'.md5sums')).read_bytes())
    with tarfile.open(candidate,'r:') as archive:
        for suffix in (PACKAGE,PACKAGE+'.md5sums'):
            require(read_member(archive,STATUS+suffix)==(metadata/suffix).read_bytes(),
                    'Candidate package metadata mismatch')
        for name,digest in wanted.items():
            require(hashlib.md5(read_member(archive,name)).hexdigest()==digest,
                    'Candidate package payload mismatch: '+name)
    return dict(candidate_verified_files=len(wanted),package=PACKAGE,version=NEW,diagnostic_only=True)

if __name__=='__main__':
    require(len(sys.argv)==4 and sys.argv[1] in ('source','candidate'),'Invalid verification mode')
    fn=verify_source if sys.argv[1]=='source' else verify_candidate
    print(json.dumps(fn(sys.argv[2],Path(sys.argv[3])),sort_keys=True))
