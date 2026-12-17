"""Verify an exact Debian package payload and Distroless package inventory.

Qualification only; refuse dependency changes, missing package metadata,
unowned library changes, and inconsistent file checksums.
"""
import hashlib
import json
import re
import subprocess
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

# Only the observed, authenticated version-linked contract change is admitted.
# Other dependency edits require a full package-managed rebuild.
BREAKS = ('freeradius (<< 3.2.7+dfsg-1+deb13u1), libssl3 (<< {version}), '
          'openssh-client (<< 1:9.4p1), openssh-server (<< 1:9.4p1), '
          'python3-m2crypto (<< 0.38.0-4)')
PROVIDES = 'libssl3 (= {version})'
TARGETS = {'libssl3','libssl3t64'}
RELATION = re.compile(r'^([a-z0-9][a-z0-9+.-]*)(?::(any|native|amd64|all))?'
                      r'(?:\s*\((<<|<=|=|>=|>>)\s+([^\s()]+)\))?$')

def version_matches(version, operator, wanted):
    if operator is None:
        return True
    result=subprocess.run(['dpkg','--compare-versions',version,operator,wanted],
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                          timeout=5,check=False)
    require(result.returncode in (0,1),'Invalid Debian version comparison')
    return result.returncode==0

def contract_check(old,new,records):
    for name in ('Package','Architecture','Depends','Pre-Depends','Conflicts','Replaces',
                 'Multi-Arch','Essential','Protected'):
        require(old.get(name)==new.get(name),'Package contract changed: '+name)
    require(old['Package']==new['Package']==PACKAGE and old['Architecture']==new['Architecture']=='amd64'
            and old['Version']==OLD and new['Version']==NEW,'Unexpected package identity')
    require(version_matches(NEW,'>>',OLD),'Package is not an upgrade')
    for name,template in (('Breaks',BREAKS),('Provides',PROVIDES)):
        require(old.get(name)==template.format(version=OLD) and new.get(name)==template.format(version=NEW),
                'Unqualified package contract change: '+name)
    installed={}
    checked=0
    for record in records:
        name=record.get('Package')
        version=record.get('Version')
        arch=record.get('Architecture')
        require(name and version and arch in ('amd64','all') and name not in installed,
                'Incomplete or ambiguous installed package inventory')
        installed[name]=record
    require(PACKAGE in installed and installed[PACKAGE].get('Version')==OLD
            and 'libssl3' not in installed,'Unexpected OpenSSL provider inventory')
    for name,record in installed.items():
        if name==PACKAGE:
            continue
        # No alternative provider of either name: no ambiguous resolution.
        for term in (record.get('Provides') or '').split(','):
            if re.search(r'(?<![a-z0-9+.-])libssl3(?:t64)?(?![a-z0-9+.-])',term):
                raise RuntimeError('Alternative OpenSSL provider: '+name)
        for field in ('Depends','Pre-Depends','Recommends','Suggests','Enhances',
                      'Breaks','Conflicts','Replaces'):
            for term in re.split(r'[,|]',record.get(field) or ''):
                if not re.search(r'(?<![a-z0-9+.-])libssl3(?:t64)?(?![a-z0-9+.-])',term):
                    continue
                match=RELATION.fullmatch(term.strip())
                require(match is not None and match.group(1) in TARGETS,
                        'Unsupported reverse package relationship: '+name+' '+field)
                _,qualifier,operator,wanted=match.groups()
                # Conservative: refuse unusual multiarch resolution; native/all
                # inventory is fixed. Each relationship must retain truth value.
                require(qualifier is None,'Qualified reverse dependency requires full rebuild')
                before=version_matches(OLD,operator,wanted)
                after=version_matches(NEW,operator,wanted)
                require(before==after,'Reverse package relationship changed: '+name+' '+field)
                if field in ('Breaks','Conflicts'):
                    require(not after,'Installed package incompatible with updated OpenSSL: '+name)
                checked+=1
    # No installed package or virtual provider affected by the one changed
    # Breaks threshold (libssl3). All other Breaks terms remain byte-identical.
    return dict(exact_version_linked_relationships_verified=True,
                reverse_relationships_checked=checked,installed_packages_checked=len(installed))


def already_patched_contract(installed, package, records):
    """Prove the base already contains the exact authenticated package version."""
    fields=('Package','Architecture','Version','Depends','Pre-Depends','Breaks',
            'Conflicts','Replaces','Provides','Multi-Arch','Essential','Protected')
    # Distroless status.d stores one control stanza per installed package;
    # unlike the monolithic dpkg status file, it omits the Status field.
    require(installed.get('Status') in (None,'install ok installed'),
            'Base OpenSSL package has a non-installed dpkg status')
    require(installed.get('Package')==package.get('Package')==PACKAGE
            and installed.get('Architecture')==package.get('Architecture')=='amd64'
            and installed.get('Version')==package.get('Version')==NEW,
            'Base is not already at the authenticated patched package version')
    for name in fields:
        require(installed.get(name)==package.get(name),
                'Installed package differs from authenticated package: '+name)
    inventory={}
    for record in records:
        name,version,arch=record.get('Package'),record.get('Version'),record.get('Architecture')
        require(name and version and arch in ('amd64','all') and name not in inventory,
                'Incomplete or ambiguous installed package inventory')
        inventory[name]=record
    require(PACKAGE in inventory and inventory[PACKAGE].get('Version')==NEW
            and 'libssl3' not in inventory,
            'Unexpected already-patched OpenSSL provider inventory')
    for name,record in inventory.items():
        if name==PACKAGE:
            continue
        for term in (record.get('Provides') or '').split(','):
            if re.search(r'(?<![a-z0-9+.-])libssl3(?:t64)?(?![a-z0-9+.-])',term):
                raise RuntimeError('Alternative OpenSSL provider: '+name)
    return dict(already_patched_base=True,
                authenticated_package_metadata_matches=True,
                installed_packages_checked=len(inventory))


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
        records=[]
        for member in archive.getmembers():
            if (member.isfile() and member.name.startswith(STATUS)
                and not member.name.endswith('.md5sums')):
                record=control(read_member(archive,member.name))
                if record.get('Package') and record.get('Version'):
                    records.append(record)
                    inventory.append(dict(package=record['Package'],version=record['Version'],
                        architecture=record.get('Architecture'),provides=record.get('Provides')))
        print('OPENSSL_CONTRACT_DIAGNOSTIC '+json.dumps(dict(changes=changes,
              installed=sorted(inventory,key=lambda x:(x['package'],x['version'])),
              diagnostic_only=True),sort_keys=True),file=sys.stderr,flush=True)
        if old.get('Version') == NEW:
            compatibility=already_patched_contract(old,new,records)
            previous=sums(read_member(archive,STATUS+PACKAGE+'.md5sums'))
            require(previous==wanted,
                    'Already-patched base package file inventory differs from authenticated package')
            names=set(archive.getnames())
            require(LIBRARIES <= names, 'Already-patched base OpenSSL libraries missing')
            for name,digest in wanted.items():
                if name in names:
                    require(hashlib.md5(read_member(archive,name)).hexdigest()==digest,
                            'Already-patched base package payload mismatch: '+name)
                else:
                    require(name not in LIBRARIES,
                            'Already-patched base is missing an OpenSSL library')
            allowed=set(wanted)|{STATUS+PACKAGE,STATUS+PACKAGE+'.md5sums'}
            for path in overlay.rglob('*'):
                if path.is_dir() and not path.is_symlink():
                    continue
                name=str(path.relative_to(overlay))
                require(name in allowed, 'Unexpected overlay path: '+name)
                require(path.is_file() and not path.is_symlink(),
                        'Non-regular overlay payload: '+name)
                if name in wanted:
                    require(hashlib.md5(path.read_bytes()).hexdigest()==wanted[name],
                            'Authenticated package payload mismatch: '+name)
            for name in wanted:
                require((overlay/name).is_file() and not (overlay/name).is_symlink(),
                        'Missing authenticated package file: '+name)
            return dict(package=PACKAGE,old=NEW,new=NEW,verified_payload_files=len(wanted),
                        dependency_contract_unchanged=True,diagnostic_only=True,**compatibility)
        compatibility=contract_check(old,new,records)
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
                dependency_contract_unchanged=False,**compatibility,diagnostic_only=True)

def non_package_inventory(archive, allowed):
    """Compare all non-directory payloads, including links and ownership.
    Directory metadata and archive timestamps are deliberately not attested.
    """
    inventory = {}
    seen = set()
    for member in archive:
        name = normalized(member.name)
        require(name not in seen, 'Duplicate archive path: '+name)
        seen.add(name)
        if member.isdir():
            require(name not in allowed, 'Package payload is a directory: '+name)
            continue
        if name in allowed:
            require(member.isfile(), 'Package payload is not regular: '+name)
            continue
        digest = ''
        if member.isfile():
            with archive.extractfile(member) as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        inventory[name] = (member.type, member.mode, member.uid, member.gid,
                           member.linkname, member.devmajor, member.devminor, digest)
    return inventory

def verify_non_package_payload(original, candidate, allowed):
    with tarfile.open(original, 'r:') as before, tarfile.open(candidate, 'r:') as after:
        a = non_package_inventory(before, allowed)
        b = non_package_inventory(after, allowed)
    differences = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
    require(not differences, 'Unexpected non-package payload changes: '+repr(differences[:20]))
    return len(a)

def verify_candidate(candidate,overlay,original):
    metadata=overlay/STATUS
    wanted=sums((metadata/(PACKAGE+'.md5sums')).read_bytes())
    with tarfile.open(candidate,'r:') as archive:
        installed_control=control(read_member(archive,STATUS+PACKAGE))
        expected_control=control((metadata/PACKAGE).read_bytes())
        records=[]
        for member in archive.getmembers():
            if (member.isfile() and member.name.startswith(STATUS)
                and not member.name.endswith('.md5sums')):
                record=control(read_member(archive,member.name))
                if record.get('Package') and record.get('Version'):
                    records.append(record)
        if installed_control.get('Version')==NEW:
            already_patched_contract(installed_control,expected_control,records)
        else:
            require(read_member(archive,STATUS+PACKAGE)==(metadata/PACKAGE).read_bytes(),
                    'Candidate package metadata mismatch')
        require(read_member(archive,STATUS+PACKAGE+'.md5sums')==
                (metadata/(PACKAGE+'.md5sums')).read_bytes(),
                'Candidate package checksum metadata mismatch')
        for name,digest in wanted.items():
            require(hashlib.md5(read_member(archive,name)).hexdigest()==digest,
                    'Candidate package payload mismatch: '+name)
    allowed = set(wanted)|{STATUS+PACKAGE,STATUS+PACKAGE+'.md5sums'}
    count = verify_non_package_payload(original, candidate, allowed)
    return dict(candidate_verified_files=len(wanted), unchanged_non_package_payloads=count,
                package=PACKAGE,version=NEW,diagnostic_only=True)

if __name__=='__main__':
    require((len(sys.argv)==4 and sys.argv[1]=='source') or
            (len(sys.argv)==5 and sys.argv[1]=='candidate'),'Invalid verification mode')
    result = (verify_source(sys.argv[2],Path(sys.argv[3])) if sys.argv[1]=='source' else
              verify_candidate(sys.argv[2],Path(sys.argv[3]),sys.argv[4]))
    print(json.dumps(result,sort_keys=True))
