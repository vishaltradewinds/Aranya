"""Diagnostic only: compare exact scanner OS findings to authenticated APT indexes.
A newer package is not evidence that a CVE is fixed. Never install packages here.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

PACKAGE = re.compile(r'[a-z0-9][a-z0-9+.-]+\Z')
VERSION = re.compile(r'[0-9][a-zA-Z0-9.+:~\-]*\Z')

def require(ok, message):
    if not ok:
        raise ValueError(message)

def inventory(doc):
    require(isinstance(doc,dict) and isinstance(doc.get('Results'),list)
            and bool(doc['Results']), 'Missing scan results')
    findings = {}
    os_seen = False
    for result in doc['Results']:
        if result.get('Class') != 'os-pkgs':
            continue
        os_seen = True
        require(result.get('Type') == 'debian', 'Unexpected OS family')
        for item in result.get('Vulnerabilities') or []:
            pkg, version = item['PkgName'], item['InstalledVersion']
            fix = item.get('FixedVersion') or ''
            require(PACKAGE.fullmatch(pkg) and VERSION.fullmatch(version),
                    'Invalid package or version')
            require(not fix or VERSION.fullmatch(fix), 'Unsupported fix version expression')
            require(item.get('Severity') in ('HIGH','CRITICAL'), 'Unexpected severity')
            key = (pkg, version, item['VulnerabilityID'])
            row = dict(package=pkg,installed=version,id=item['VulnerabilityID'],
                       severity=item['Severity'],scanner_fix=fix)
            require(key not in findings or findings[key]==row,'Conflicting duplicate finding')
            findings[key] = row
    require(os_seen,'Missing Debian OS scan evidence')
    require(len(findings)<=1000,'Unbounded scan inventory')
    return [findings[key] for key in sorted(findings)]

def command(*args):
    return subprocess.run(args, check=True, text=True, capture_output=True,
                          timeout=20, env={**os.environ,'LC_ALL':'C'}).stdout

def apt_candidate(pkg, installed):
    # All package names originate from the validated scanner inventory.
    local = command('dpkg-query','-W','-f=${Version}',pkg).strip()
    require(local == installed, 'Scanner and local installed version differ: '+pkg)
    output = command('apt-cache','policy',pkg)
    candidates = re.findall(r'^\s*Candidate:\s*(\S+)\s*$',output,re.MULTILINE)
    require(len(candidates)==1,'Missing or ambiguous APT candidate: '+pkg)
    value = candidates[0]
    if value == '(none)':
        return None
    require(VERSION.fullmatch(value),'Invalid APT candidate version')
    return value

def compare(a, operator, b):
    p = subprocess.run(['dpkg','--compare-versions',a,operator,b],timeout=5)
    require(p.returncode in (0,1),'Invalid Debian version comparison')
    return p.returncode == 0

def review(doc, candidate=apt_candidate, version_compare=compare):
    rows = inventory(doc)
    packages = {}
    for row in rows:
        key = (row['package'],row['installed'])
        if key not in packages:
            packages[key] = candidate(*key)
        available = packages[key]
        newer = available is not None and version_compare(available,'gt',row['installed'])
        fix = row['scanner_fix']
        if available is None:
            state = 'NO_APT_CANDIDATE'
        elif not newer:
            state = 'NO_NEWER_APT_CANDIDATE'
        elif not fix:
            state = 'NEWER_VERSION_FIX_UNVERIFIED'
        elif version_compare(available,'ge',fix):
            state = 'REPORTED_FIX_VERSION_AVAILABLE_RESCAN_REQUIRED'
        else:
            state = 'NEWER_VERSION_BELOW_REPORTED_FIX'
        row.update(apt_candidate=available, disposition=state)
    return dict(diagnostic_only=True, packages=len(packages), findings=len(rows),
                rows=rows, remediation_verified=False, release_authorized=False)

if __name__=='__main__':
    require(len(sys.argv)==2,'Expected one scan path')
    print(json.dumps(review(json.loads(Path(sys.argv[1]).read_text())),indent=2,sort_keys=True))
