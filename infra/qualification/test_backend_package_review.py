"""Bounded deterministic tests; no APT or network access."""
import unittest
from backend_package_review import review, inventory

def finding(pkg='libexample',version='1',fix='',vid='CVE-fixture'):
    return dict(PkgName=pkg,InstalledVersion=version,FixedVersion=fix,
                VulnerabilityID=vid,Severity='HIGH')

def scan(*rows):
    return {'Results':[{'Class':'os-pkgs','Type':'debian','Vulnerabilities':list(rows)}]}

def compare(a, op, b):
    return int(a)>int(b) if op=='gt' else int(a)>=int(b)

class ReviewTests(unittest.TestCase):
    def test_no_upgrade(self):
        self.assertEqual(review(scan(finding()),lambda *a:'1',compare)['rows'][0]['disposition'],
                         'NO_NEWER_APT_CANDIDATE')
    def test_newer_without_fix_is_unverified(self):
        result=review(scan(finding()),lambda *a:'2',compare)
        self.assertEqual(result['rows'][0]['disposition'],'NEWER_VERSION_FIX_UNVERIFIED')
        self.assertFalse(result['remediation_verified'])
        self.assertFalse(result['release_authorized'])
    def test_reported_fix_available(self):
        self.assertEqual(review(scan(finding(fix='2')),lambda *a:'2',compare)['rows'][0]['disposition'],
                         'REPORTED_FIX_VERSION_AVAILABLE_RESCAN_REQUIRED')
    def test_below_fix(self):
        self.assertEqual(review(scan(finding(fix='3')),lambda *a:'2',compare)['rows'][0]['disposition'],
                         'NEWER_VERSION_BELOW_REPORTED_FIX')
    def test_missing_candidate(self):
        self.assertEqual(review(scan(finding()),lambda *a:None,compare)['rows'][0]['disposition'],
                         'NO_APT_CANDIDATE')
    def test_duplicate_and_cache(self):
        calls=[]
        def candidate(*args):
            calls.append(args);return '1'
        result=review(scan(finding(),finding(),finding(vid='CVE-second')),candidate,compare)
        self.assertEqual((result['findings'],result['packages'],len(calls)),(2,1,1))
    def test_injection_rejected(self):
        with self.assertRaises(ValueError):
            inventory(scan(finding(pkg='--help')))
    def test_missing_os_evidence(self):
        with self.assertRaises(ValueError):
            inventory({'Results':[{'Class':'lang-pkgs'}]})
    def test_wrong_distribution(self):
        with self.assertRaises(ValueError):
            inventory({'Results':[{'Class':'os-pkgs','Type':'alpine'}]})
    def test_conflicting_duplicate(self):
        with self.assertRaises(ValueError):
            inventory(scan(finding(),finding(fix='2')))

if __name__=='__main__':
    unittest.main()
