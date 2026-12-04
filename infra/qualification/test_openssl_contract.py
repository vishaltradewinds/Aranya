"""Negative and positive tests for the narrowly admitted Debian contract change."""
import unittest
from verify_openssl_overlay import OLD,NEW,BREAKS,PROVIDES,contract_check

def ssl(version):
    return {'Package':'libssl3t64','Architecture':'amd64','Version':version,
        'Depends':'libc6 (>= 2.34)','Breaks':BREAKS.format(version=version),
        'Provides':PROVIDES.format(version=version),'Multi-Arch':'same'}

def other(**fields):
    return {'Package':'fixture-consumer','Architecture':'amd64','Version':'1',**fields}

class ContractTests(unittest.TestCase):
    def check(self,*records,old=None,new=None):
        old=old or ssl(OLD)
        new=new or ssl(NEW)
        return contract_check(old,new,[old,*records])
    def test_exact_upgrade(self):
        result=self.check(other(Depends='libssl3t64 (>= 3.5.9-1~deb13u1)'))
        self.assertTrue(result['exact_version_linked_relationships_verified'])
        self.assertEqual(result['reverse_relationships_checked'],1)
    def test_unversioned_virtual_dependency(self):
        self.assertEqual(self.check(other(Depends='libssl3'))['reverse_relationships_checked'],1)
    def test_unrelated_relationship(self):
        self.assertEqual(self.check(other(Depends='libssl3t64-extra'))['reverse_relationships_checked'],0)
    def test_pinned_old_dependency(self):
        with self.assertRaises(RuntimeError):self.check(other(Depends='libssl3 (= '+OLD+')'))
    def test_new_break(self):
        with self.assertRaises(RuntimeError):self.check(other(Breaks='libssl3t64 (>= '+NEW+')'))
    def test_already_conflicting(self):
        with self.assertRaises(RuntimeError):self.check(other(Conflicts='libssl3'))
    def test_other_provider(self):
        with self.assertRaises(RuntimeError):self.check(other(Provides='libssl3 (= '+NEW+')'))
    def test_real_legacy_package(self):
        with self.assertRaises(RuntimeError):self.check(other(Package='libssl3'))
    def test_unqualified_relation(self):
        with self.assertRaises(RuntimeError):self.check(other(Depends='libssl3:any'))
    def test_changed_depends(self):
        with self.assertRaises(RuntimeError):self.check(new={**ssl(NEW),'Depends':'libc6 (>= 2.41)'})
    def test_changed_breaks(self):
        with self.assertRaises(RuntimeError):self.check(new={**ssl(NEW),'Breaks':BREAKS.format(version=NEW)+', fixture-consumer'})
    def test_changed_provides(self):
        with self.assertRaises(RuntimeError):self.check(new={**ssl(NEW),'Provides':'libssl3'})
    def test_duplicate_inventory(self):
        with self.assertRaises(RuntimeError):self.check(other(),other())
    def test_unknown_arch(self):
        with self.assertRaises(RuntimeError):self.check(other(Architecture='arm64'))

if __name__=='__main__':
    unittest.main()
