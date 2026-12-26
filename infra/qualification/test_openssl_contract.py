"""Negative and positive tests for the narrowly admitted Debian contract change."""
import unittest
import io
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from verify_openssl_overlay import OLD,NEW,BREAKS,PROVIDES,contract_check,already_patched_contract,verify_non_package_payload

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


class AlreadyPatchedBaseTests(unittest.TestCase):
    def records(self, package=None, *others):
        package=package or {**ssl(NEW),'Status':'install ok installed'}
        return [package,*others]

    def test_authenticated_already_patched_base(self):
        package={**ssl(NEW),'Status':'install ok installed'}
        result=already_patched_contract(package,ssl(NEW),self.records(package))
        self.assertTrue(result['already_patched_base'])
        self.assertTrue(result['authenticated_package_metadata_matches'])

    def test_already_patched_metadata_mismatch(self):
        package={**ssl(NEW),'Status':'install ok installed','Depends':'libc6 (>= 2.41)'}
        with self.assertRaises(RuntimeError):
            already_patched_contract(package,ssl(NEW),self.records(package))

    def test_distroless_status_d_record_without_status_field(self):
        package=ssl(NEW)
        result=already_patched_contract(package,ssl(NEW),self.records(package))
        self.assertTrue(result['already_patched_base'])

    def test_not_installed_status_rejected(self):
        package={**ssl(NEW),'Status':'deinstall ok config-files'}
        with self.assertRaises(RuntimeError):
            already_patched_contract(package,ssl(NEW),self.records(package))

    def test_old_version_is_not_already_patched(self):
        package={**ssl(OLD),'Status':'install ok installed'}
        with self.assertRaises(RuntimeError):
            already_patched_contract(package,ssl(NEW),self.records(package))

    def test_alternative_provider_rejected(self):
        package={**ssl(NEW),'Status':'install ok installed'}
        with self.assertRaises(RuntimeError):
            already_patched_contract(package,ssl(NEW),
                self.records(package,other(Package='foreign-ssl',Provides='libssl3 (= '+NEW+')')))


class PayloadTests(unittest.TestCase):
    def archive(self, path, entries):
        with tarfile.open(path, 'w') as archive:
            for name, data, mode, uid, link in entries:
                member = tarfile.TarInfo(name)
                member.mode, member.uid = mode, uid
                if link:
                    member.type, member.linkname = tarfile.SYMTYPE, link
                    archive.addfile(member)
                else:
                    member.size = len(data)
                    archive.addfile(member, io.BytesIO(data))
    def compare(self, after):
        with TemporaryDirectory() as temp:
            a, b = Path(temp)/'a.tar', Path(temp)/'b.tar'
            self.archive(a, [('app/server.js',b'base',0o644,65532,''),
                             ('app/link',b'',0o777,65532,'server.js'),
                             ('ssl',b'old',0o644,0,'')])
            self.archive(b, after)
            return verify_non_package_payload(a,b,{'ssl'})
    def fixtures(self):
        return [('app/server.js',b'base',0o644,65532,''),
                ('app/link',b'',0o777,65532,'server.js'),
                ('ssl',b'new',0o644,0,'')]
    def test_only_package_changes(self):
        self.assertEqual(self.compare(self.fixtures()),2)
    def test_application_bytes_change(self):
        rows=self.fixtures(); rows[0]=('app/server.js',b'changed',0o644,65532,'')
        with self.assertRaises(RuntimeError): self.compare(rows)
    def test_application_owner_change(self):
        rows=self.fixtures(); rows[0]=('app/server.js',b'base',0o644,0,'')
        with self.assertRaises(RuntimeError): self.compare(rows)
    def test_link_change(self):
        rows=self.fixtures(); rows[1]=('app/link',b'',0o777,65532,'other.js')
        with self.assertRaises(RuntimeError): self.compare(rows)
    def test_unexpected_added_file(self):
        with self.assertRaises(RuntimeError): self.compare(self.fixtures()+[('extra',b'x',0o644,0,'')])
    def test_unexpected_removed_file(self):
        with self.assertRaises(RuntimeError): self.compare(self.fixtures()[1:])
    def test_duplicate_path(self):
        with self.assertRaises(RuntimeError): self.compare(self.fixtures()+[self.fixtures()[0]])

if __name__=='__main__':
    unittest.main()
