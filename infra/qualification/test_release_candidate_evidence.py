import json
import hashlib
from scan_archive_receipt import SCANNER, create_receipt, digest
import io
import tarfile
import tempfile
import unittest
from pathlib import Path
from release_candidate_evidence import verify, verify_preferred_lab_profile
from retain_qualified_images import verified_custody_evidence,frontend_tag

class CandidateEvidence(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.commit="a"*40
        self.api="sha256:"+"b"*64
        self.web="sha256:"+"c"*64
        self.put("source-commit.txt",self.commit)
        self.put("base.txt","cgr.dev/chainguard/wolfi-base@sha256:"+"d"*64)
        self.put("image.txt",self.api+" 10001:10001")
        self.put("paired-web/web-openssl-image.txt",self.web+" 65532:65532")
        for name in ("native-image.txt","native-mqtt-image.txt"):
            self.put(name,self.api)
        self.put("paired-web/web-openssl-browser-image.txt",self.web)
        for name in ("paired-web/paired-image-identities.txt","paired-web/full-paired-image-identities.txt","paired-web/full-grant-paired-image-identities.txt","paired-web/full-identity-paired-image-identities.txt","paired-web/full-commercial-paired-image-identities.txt"):
            self.put(name,"api "+self.api+"\nweb "+self.web)
        for name,os_type,image in (("scan.json","wolfi",self.api),("paired-web/web-openssl-audit.json","debian",self.web)):
            self.put(name,json.dumps({"Metadata":{"ImageID":image},"Results":[{"Class":"os-pkgs","Type":os_type}]}))
        for name in ("sbom.cdx.json","paired-web/web-openssl-sbom.cdx.json"):
            self.put(name,json.dumps({"bomFormat":"CycloneDX","components":[{"name":"fixture"}]}))
        for name in ("native-ownership.json","native-tenant-security.json","native-evidence.json",
                     "native-tls.txt","native-recovery.txt","native-mqtt.txt","paired-web/web-openssl-browser.txt",
                     "paired-web/full-department-browser.txt","paired-web/full-gateway-browser.txt",
                     "paired-web/full-dossier-http.txt","paired-web/full-dossier-fixture.txt"):
            self.put(name,"fixture evidence")
        for receipt,scan,sbom,image in (("scan-archive-receipt.json","scan.json","sbom.cdx.json",self.api),
            ("paired-web/web-scan-archive-receipt.json","paired-web/web-openssl-audit.json","paired-web/web-openssl-sbom.cdx.json",self.web)):
            self.put(receipt,json.dumps(dict(contract="ARANYA-SCAN-ARCHIVE-RECEIPT/1",
                source_commit=self.commit,image_id=image,archive_sha256="f"*64,scanner=SCANNER,
                scan_sha256=hashlib.sha256((self.root/scan).read_bytes()).hexdigest(),
                sbom_sha256=hashlib.sha256((self.root/sbom).read_bytes()).hexdigest(),
                archive_config_verified=True,same_archive_scan_and_sbom=True,production_authorized=False)))
        self.forest_report={"contract":"ARANYA-FOREST-CONSOLIDATION-BROWSER/1","preparedness_reference_and_revocation":True,"ecology_complete_and_incomplete":True,"session_draft_network_retry":True,"encrypted_backup_reload_and_restore":True,"wrong_passphrase_rejected":True,"tampered_ciphertext_rejected":True,"acknowledged_draft_idempotent_replay":True,"session_cleanup":True,"synthetic":True,"production_authorized":False,"network_fault_injection":True,"offline_login_qualified":False}
        self.put("paired-web/full-department-browser.txt","FOREST_CONSOLIDATION_ACCEPTANCE "+json.dumps(self.forest_report))
        self.put("paired-web/full-grant-history-browser.json",json.dumps({"reviewer_grant_live_browser_read_checks":57,"explicit_http_mutation_checks":10,"intercepted_api":False,"production_authorized":False}))
        self.put("paired-web/full-grant-governed-browser.json",json.dumps({"governed_reviewer_grant_live_browser_checks":26,"actual_browser_posts":6,"intercepted_api":False,"production_authorized":False}))
        self.put("paired-web/full-identity-read-browser.json",json.dumps({"identity_live_browser_checks":16,"intercepted_api":False,"production_authorized":False}))
        self.put("paired-web/full-identity-governed-browser.json",json.dumps({"governed_identity_live_browser_checks":30,"live_provider_login_checks":14,"intercepted_api":False,"production_authorized":False}))
        commercial={key:True for key in ("committed_task_evidence","independent_documentary_review","multi_object_review_and_handover",
                    "lost_committed_upload_recovery","lost_committed_outcome_recovery","current_identity_revocation","review_grant_revocation")}
        commercial.update(commercial_browser_checks=117,production_sign_in=False,production_authorized=False)
        self.put("paired-web/full-commercial-browser.json",json.dumps(commercial))
        self.put("paired-web/full-epoch-read-browser.json",json.dumps({"epoch_dashboard_live_checks":19,"intercepted_api":False,"production_authorized":False}))
        self.put("paired-web/full-commercial-identity-readiness.json",json.dumps({"read_only_transaction":True}))
        self.put("paired-web/full-commercial-verifier.txt","\n".join(json.dumps(v) for v in (
            {"field_preparation_separate_fixture":True,"field_fixture_image_id":"sha256:"+"e"*64,
             "networkless_verifier_image_id":self.api,"production_authorized":False},
            {"committed_field_measurement_checks":8,"networkless_calculation":True,"production_authorized":False})))
        for probe in ("commercial_native_probe","commercial_read_login_probe","commercial_reviewer_login_probe",
                      "commercial_handover_native_probe","commercial_write_probe","commercial_mediated_api_probe",
                      "commercial_review_write_probe","commercial_mediated_review_probe","commercial_handover_write_probe",
                      "commercial_mediated_handover_probe","commercial_challenge_probe","commercial_source_event_probe",
                      "commercial_source_authority_probe","commercial_source_attested_probe","commercial_source_governance_probe",
                      "commercial_epoch_application_probe","commercial_identity_native_probe","commercial_identity_canonical_probe"):
            self.put("paired-web/commercial-fixture-"+probe+".txt","fixture evidence")
        self.put("paired-web/full-commercial-grant-recovery.txt","Canonical linkage recovery: 17 manifests matched; fixture")
        self.put("paired-web/full-epoch-mutation-fixture-browser.json",json.dumps({"epoch_scoped_live_browser_checks":34,"intercepted_api":False,"production_authorized":False}))
        self.put("paired-web/full-epoch-mutation-fixture-identities.txt","fixture sha256:"+"e"*64+"\nweb "+self.web)
        self.put("paired-web/full-epoch-mutation-fixture-server.txt","\n".join(json.dumps({"epoch_browser_mutation":op,
            "persistent_state_verified":True,"unscoped_object_unchanged":True,"receipt_immutable":op!="transition","production_authorized":False})
            for op in ("transition","review","handover")))
        self.put("paired-web/full-epoch-mutation-paired-image-identities.txt","api "+self.api+"\nweb "+self.web)
        self.put("paired-web/full-epoch-mutation-exact-api.jsonl","\n".join(json.dumps({"exact_epoch_api_operation":op,
            "clean_runtime":True,"production_authorized":False}) for op in ("prepare","transition","review","handover")))
        self.put("paired-web/full-department-login-fixture.json",json.dumps({"restricted_login_sql_checks":38,"restricted_router_checks":56,"department_profile_denials":4,"live_api_role_changed":False,"synthetic":True}))
        self.put("paired-web/full-lifecycle-login-fixture.json",json.dumps({"lifecycle_direct_login_checks":40,"lifecycle_write_mediation_verified":False,"network_http_verified":False,"production_rls_installed":False}))
        self.put("paired-web/full-lifecycle-read-native.json","fixture native lifecycle evidence")
        self.put("paired-web/full-department-login-fixture-identities.txt","fixture sha256:"+"e"*64+"\napi "+self.api)
    def put(self,name,content):
        p=self.root/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(content)
    def check(self):
        return verify(self.root,self.commit,self.api,self.web)
    def wolfi_fixture(self):
        # Use distinct, actual Wolfi evidence paths. Never relabel an OS scan.
        old=self.root
        self.root=old/"wolfi"
        mapping={
            "paired-web/web-openssl-image.txt":"image.txt",
            "paired-web/web-openssl-audit.json":"scan.json",
            "paired-web/web-openssl-sbom.cdx.json":"sbom.cdx.json",
            "paired-web/web-scan-archive-receipt.json":"scan-archive-receipt.json",
            "paired-web/web-openssl-browser.txt":"paired-browser/web-wolfi-node24-browser.txt",
            "paired-web/web-openssl-browser-image.txt":"paired-browser/web-wolfi-node24-browser-image.txt",
        }
        for p in list(old.rglob("*")):
            if not p.is_file():
                continue
            name=p.relative_to(old).as_posix()
            target=mapping.get(name)
            if target is None:
                target=("paired-browser/"+name.removeprefix("paired-web/") if name.startswith("paired-web/")
                        else "paired-api/"+name)
            self.put(target,p.read_text())
        self.put("source-commit.txt",self.commit)
        self.put("base.txt",(self.root/"paired-api/base.txt").read_text())
        self.put("runtime.json",json.dumps(dict(node="v24.22.3",uid=65532,gid=65532,
            diagnostic_runtime_deviation=True,production_authorized=False)))
        self.put("scan.json",json.dumps({"Metadata":{"ImageID":self.web},
            "Results":[{"Class":"os-pkgs","Type":"wolfi"}]}))
        receipt=json.loads((self.root/"scan-archive-receipt.json").read_text())
        receipt["scan_sha256"]=hashlib.sha256((self.root/"scan.json").read_bytes()).hexdigest()
        self.put("scan-archive-receipt.json",json.dumps(receipt))
        self.put("governed-pair-identities.txt","api "+self.api+"\nweb "+self.web)
        self.put("governed-browser.json",json.dumps(dict(forest_governed_live_browser_checks=18,
            intercepted_api=False,browser_execution_authorized=False,production_authorized=False)))
        self.put("paired-api/governed-recording.json",json.dumps(dict(browser_recording_verified=True,
            production_authorized=False,restricted_execution=dict(actual_restricted_executor_login=True,
                execution_digest_parity=True,execution_rollback_verified=True,restricted_reactivation=True,
                restricted_execution_denials=31,concurrent_capability_denials=1,observed_executor_lock_waits=1,
                restricted_transaction_races=1,production_authorized=False,restricted_enrollment=False,
                restricted_revocation=False))))
    def check_wolfi(self):
        return verify(self.root,self.commit,self.api,self.web,"wolfi-node24")
    def test_custody_frontend_profile_tags(self):
        self.assertEqual(frontend_tag({}),"aranya-web-openssl-diagnostic:latest")
        self.assertEqual(frontend_tag({"frontend_evidence_profile":"wolfi-node24"}),
                         "aranya-web-wolfi-diagnostic:latest")
        with self.assertRaises(ValueError):
            frontend_tag({"frontend_evidence_profile":"unqualified"})
    def test_wolfi_custody_recomputes_profile_evidence(self):
        self.wolfi_fixture()
        self.put("checkout-provenance.json",json.dumps(dict(checkout=self.commit,pr_head=self.commit,
            event="workflow_dispatch",run_id="123",run_attempt="1",lab_only=True,
            platform="linux/amd64",frontend_credential_lab=True,frontend_api_url="http://127.0.0.1:8000",
            byte_reproducibility_claimed=False,production_authorized=False)))
        manifest=self.check_wolfi()
        self.put("candidate-manifest.json",json.dumps(manifest))
        self.assertEqual(verified_custody_evidence(self.root,"123","1",self.commit)[0],manifest)
        manifest["frontend_evidence_profile"]="debian-openssl"
        self.put("candidate-manifest.json",json.dumps(manifest))
        with self.assertRaises(ValueError):
            verified_custody_evidence(self.root,"123","1",self.commit)
    def test_fresh_wolfi_requires_current_exact_patch(self):
        self.wolfi_fixture()
        with self.assertRaises(ValueError):
            verify(self.root,self.commit,self.api,self.web,"wolfi-node24",fresh=True)
        # Historical evidence remains reproducible, not current acceptance.
        self.check_wolfi()
        runtime=json.loads((self.root/"runtime.json").read_text())
        runtime["node"]="v24.24.0"
        self.put("runtime.json",json.dumps(runtime))
        verify(self.root,self.commit,self.api,self.web,"wolfi-node24",fresh=True)
        self.check_wolfi()
        for version in ("v24.23.0","v24.25.0","v25.0.0"):
            runtime["node"]=version
            self.put("runtime.json",json.dumps(runtime))
            with self.assertRaises(ValueError):
                self.check_wolfi()

    def test_wolfi_profile_complete(self):
        self.wolfi_fixture()
        result=self.check_wolfi()
        self.assertEqual(result["frontend_evidence_profile"],"wolfi-node24")
        self.assertTrue(result["exact_paired_governed_forest_recording_qualified"])
        self.assertFalse(result["release_authorized"])
        self.assertIn("paired-browser/full-paired-image-identities.txt",result["artifact_evidence_sha256"])
    def test_wolfi_rejects_wrong_profile_and_os(self):
        self.wolfi_fixture()
        with self.assertRaises(ValueError):self.check()
        self.put("scan.json",json.dumps({"Results":[{"Class":"os-pkgs","Type":"debian"}]}))
        with self.assertRaises(ValueError):self.check_wolfi()
    def test_wolfi_rejects_missing_native_evidence(self):
        self.wolfi_fixture()
        (self.root/"paired-api/native-mqtt.txt").unlink()
        with self.assertRaises(ValueError):self.check_wolfi()
    def test_wolfi_rejects_browser_execution_authority(self):
        self.wolfi_fixture()
        p=self.root/"governed-browser.json"
        v=json.loads(p.read_text())
        v["browser_execution_authorized"]=True
        self.put("governed-browser.json",json.dumps(v))
        with self.assertRaises(ValueError):self.check_wolfi()
    def test_wolfi_rejects_runtime_or_pair_substitution(self):
        self.wolfi_fixture()
        for name,change in (
            ("runtime.json",{"node":"v22.23.5"}),
            ("paired-api/governed-recording.json",{"production_authorized":True}),
        ):
            with self.subTest(name=name):
                p=self.root/name
                original=p.read_text()
                self.put(name,json.dumps({**json.loads(original),**change}))
                with self.assertRaises(ValueError):self.check_wolfi()
                self.put(name,original)
        self.put("governed-pair-identities.txt","api "+self.web+"\nweb "+self.api)
        with self.assertRaises(ValueError):self.check_wolfi()
    def test_complete(self):
        report=self.check()
        self.assertFalse(report["release_authorized"])
        self.assertFalse(report["production_authorized"])
        self.assertIn("paired-web/full-paired-image-identities.txt",report["artifact_evidence_sha256"])
    def test_wrong_image(self):
        self.put("native-image.txt",self.web)
        with self.assertRaises(ValueError):self.check()
    def test_missing_file(self):
        (self.root/"native-mqtt.txt").unlink()
        with self.assertRaises(ValueError):self.check()
    def test_vulnerability(self):
        self.put("scan.json",json.dumps({"Results":[{"Class":"os-pkgs","Type":"wolfi","Vulnerabilities":[{"Severity":"HIGH"}]}]}))
        with self.assertRaises(ValueError):self.check()
    def test_wrong_source(self):
        self.put("source-commit.txt","e"*40)
        with self.assertRaises(ValueError):self.check()
    def test_wrong_pair(self):
        self.put("paired-web/full-paired-image-identities.txt","api "+self.web+"\nweb "+self.api)
        with self.assertRaises(ValueError):self.check()
    def test_missing_os_scan(self):
        self.put("scan.json",'{"Results":[]}')
        with self.assertRaises(ValueError):self.check()

    def test_intercepted_grant_evidence_denied(self):
        self.put("paired-web/full-grant-history-browser.json",json.dumps({"reviewer_grant_live_browser_read_checks":57,"explicit_http_mutation_checks":10,"intercepted_api":True,"production_authorized":False}))
        with self.assertRaises(ValueError):self.check()
    def test_wrong_grant_mutation_count(self):
        self.put("paired-web/full-grant-governed-browser.json",json.dumps({"governed_reviewer_grant_live_browser_checks":26,"actual_browser_posts":5,"intercepted_api":False,"production_authorized":False}))
        with self.assertRaises(ValueError):self.check()

    def test_missing_identity_evidence(self):
        (self.root/"paired-web/full-identity-read-browser.json").unlink()
        with self.assertRaises(ValueError):self.check()
    def test_insufficient_provider_acceptance(self):
        self.put("paired-web/full-identity-governed-browser.json",json.dumps({"governed_identity_live_browser_checks":30,"live_provider_login_checks":13,"intercepted_api":False,"production_authorized":False}))
        with self.assertRaises(ValueError):self.check()
    def test_unpopulated_history_evidence(self):
        self.put("paired-web/full-grant-history-browser.json",json.dumps({"reviewer_grant_live_browser_read_checks":33,"explicit_http_mutation_checks":10,"intercepted_api":False,"production_authorized":False}))
        with self.assertRaises(ValueError):self.check()

    def test_missing_commercial_fixture(self):
        (self.root/"paired-web/commercial-fixture-commercial_source_governance_probe.txt").unlink()
        with self.assertRaises(ValueError):self.check()
    def test_insufficient_epoch_browser(self):
        self.put("paired-web/full-epoch-read-browser.json",json.dumps({"epoch_dashboard_live_checks":18,"intercepted_api":False,"production_authorized":False}))
        with self.assertRaises(ValueError):self.check()
    def test_missing_commercial_invariant(self):
        path="paired-web/full-commercial-browser.json"
        report=json.loads((self.root/path).read_text())
        report["lost_committed_upload_recovery"]=False
        self.put(path,json.dumps(report))
        with self.assertRaises(ValueError):self.check()

    def test_mutation_fixture_cannot_claim_exact_api(self):
        self.put("paired-web/full-epoch-mutation-fixture-identities.txt","fixture "+self.api+"\nweb "+self.web)
        with self.assertRaises(ValueError):self.check()
    def test_missing_mutation_persistence(self):
        path="paired-web/full-epoch-mutation-fixture-server.txt"
        self.put(path,"\n".join((self.root/path).read_text().splitlines()[:2]))
        with self.assertRaises(ValueError):self.check()
    def test_missing_populated_recovery(self):
        self.put("paired-web/full-commercial-grant-recovery.txt","empty fixture")
        with self.assertRaises(ValueError):self.check()

    def test_wrong_epoch_api_image(self):
        self.put("paired-web/full-epoch-mutation-paired-image-identities.txt","api "+self.web+"\nweb "+self.web)
        with self.assertRaises(ValueError):self.check()
    def test_missing_exact_epoch_api_lifecycle(self):
        path="paired-web/full-epoch-mutation-exact-api.jsonl"
        self.put(path,"\n".join((self.root/path).read_text().splitlines()[:3]))
        with self.assertRaises(ValueError):self.check()

    def test_missing_field_verifier_identity(self):
        self.put("paired-web/full-commercial-verifier.txt","fixture verifier")
        with self.assertRaises(ValueError):self.check()

    def test_missing_departmental_login_fixture(self):
        (self.root/"paired-web/full-department-login-fixture.json").unlink()
        with self.assertRaises(ValueError):self.check()
    def test_departmental_fixture_not_exact_image(self):
        self.put("paired-web/full-department-login-fixture-identities.txt","fixture "+self.api+"\napi "+self.api)
        with self.assertRaises(ValueError):self.check()

    def test_missing_consolidated_forest_receipt(self):
        self.put("paired-web/full-department-browser.txt","generic passed message")
        with self.assertRaises(ValueError):self.check()

    def test_duplicate_consolidated_forest_receipt(self):
        line="FOREST_CONSOLIDATION_ACCEPTANCE "+json.dumps(self.forest_report)
        self.put("paired-web/full-department-browser.txt",line+"\n"+line)
        with self.assertRaises(ValueError):self.check()

    def test_unqualified_consolidated_forest_features(self):
        for key,value in self.forest_report.items():
            if value is True:
                with self.subTest(key=key):
                    self.put("paired-web/full-department-browser.txt","FOREST_CONSOLIDATION_ACCEPTANCE "+json.dumps({**self.forest_report,key:False}))
                    with self.assertRaises(ValueError):self.check()

    def test_unsafe_forest_authority_claim(self):
        for key in ("production_authorized","offline_login_qualified"):
            with self.subTest(key=key):
                self.put("paired-web/full-department-browser.txt","FOREST_CONSOLIDATION_ACCEPTANCE "+json.dumps({**self.forest_report,key:True}))
                with self.assertRaises(ValueError):self.check()

    def test_missing_scan_receipt(self):
        (self.root/"scan-archive-receipt.json").unlink()
        with self.assertRaises(ValueError):self.check()

    def test_substituted_scan_or_sbom(self):
        for name in ("scan.json","paired-web/web-openssl-sbom.cdx.json"):
            with self.subTest(name=name):
                p=self.root/name
                original=p.read_text()
                p.write_text(original+" ")
                with self.assertRaises(ValueError):self.check()
                p.write_text(original)

    def test_wrong_receipt_binding(self):
        name="paired-web/web-scan-archive-receipt.json"
        v=json.loads((self.root/name).read_text())
        for key,value in (("image_id",self.api),("source_commit","f"*40),("scanner","unqualified"),
                          ("same_archive_scan_and_sbom",False),("production_authorized",True)):
            with self.subTest(key=key):
                self.put(name,json.dumps({**v,key:value}))
                with self.assertRaises(ValueError):self.check()

    def test_archive_receipt_creation_and_tamper(self):
        archive=self.root/"test-image.tar"
        config=json.dumps({"os":"linux","architecture":"amd64"}).encode()
        image="sha256:"+hashlib.sha256(config).hexdigest()
        with tarfile.open(archive,"w") as tar:
            for name,data in (("manifest.json",json.dumps([{"Config":"config.json"}]).encode()),("config.json",config)):
                m=tarfile.TarInfo(name);m.size=len(data);tar.addfile(m,io.BytesIO(data))
        scan=self.root/"test-scan.json"
        scan.write_text(json.dumps({"Results":[{"Class":"os-pkgs"}],"Metadata":{"ImageID":image}}))
        args=(archive,digest(archive),image,SCANNER,self.commit,scan,self.root/"sbom.cdx.json")
        receipt=create_receipt(*args)
        self.assertEqual(receipt["image_id"],image)
        self.assertTrue(receipt["same_archive_scan_and_sbom"])
        with archive.open("ab") as stream:stream.write(b"tamper")
        with self.assertRaises(ValueError):create_receipt(*args)


    def custody_fixture(self):
        provenance=dict(checkout=self.commit,pr_head=self.commit,event="workflow_dispatch",
            run_id="123",run_attempt="1",lab_only=True,platform="linux/amd64",
            frontend_credential_lab=True,frontend_api_url="http://127.0.0.1:8000",
            byte_reproducibility_claimed=False,production_authorized=False)
        self.put("checkout-provenance.json",json.dumps(provenance))
        manifest=self.check()
        self.put("candidate-manifest.json",json.dumps(manifest))
        return manifest

    def test_custody_recomputes_full_manifest(self):
        expected=self.custody_fixture()
        actual,_=verified_custody_evidence(self.root,"123","1",self.commit)
        self.assertEqual(actual,expected)
        self.put("SHA256SUMS","synthetic summary not part of candidate manifest")
        self.assertEqual(verified_custody_evidence(self.root,"123","1",self.commit)[0],expected)

    def test_custody_rejects_evidence_substitution(self):
        self.custody_fixture()
        self.put("native-evidence.json","substituted fixture")
        with self.assertRaises(ValueError):
            verified_custody_evidence(self.root,"123","1",self.commit)

    def test_custody_rejects_unlisted_evidence(self):
        self.custody_fixture()
        self.put("unlisted.txt","unexpected evidence")
        with self.assertRaises(ValueError):
            verified_custody_evidence(self.root,"123","1",self.commit)

    def test_custody_rejects_other_run_attempt_or_commit(self):
        self.custody_fixture()
        for run,attempt,commit in (("124","1",self.commit),("123","2",self.commit),("123","1","f"*40)):
            with self.subTest(run=run,attempt=attempt,commit=commit),self.assertRaises(ValueError):
                verified_custody_evidence(self.root,run,attempt,commit)

    def test_custody_rejects_unsafe_manifest(self):
        manifest=self.custody_fixture()
        manifest["release_authorized"]=True
        self.put("candidate-manifest.json",json.dumps(manifest))
        with self.assertRaises(ValueError):
            verified_custody_evidence(self.root,"123","1",self.commit)

    def preferred_lab_fixture(self):
        self.wolfi_fixture()
        manifest=self.check_wolfi()
        self.put("candidate-manifest.json",json.dumps(manifest))
        return dict(profile="wolfi-node24",scope="lab",commit=self.commit,api=self.api,
                    web=self.web,manifest_sha256=digest(self.root/"candidate-manifest.json"))

    def test_preferred_lab_explicit_profile_replays_complete_evidence(self):
        args=self.preferred_lab_fixture()
        before=(self.root/"candidate-manifest.json").read_bytes()
        result=verify_preferred_lab_profile(self.root,**args)
        self.assertTrue(result["candidate_evidence_revalidated"])
        self.assertTrue(result["historical_evidence_only"])
        self.assertTrue(result["runtime_major_version_deviation"])
        for key in ("runtime_start_authorized","default_runtime_security_gate_replaced",
                    "release_authorized","production_authorized"):
            self.assertIs(result[key],False)
        self.assertEqual((self.root/"candidate-manifest.json").read_bytes(),before)

    def test_preferred_lab_denies_managed_or_unknown_scope(self):
        args=self.preferred_lab_fixture()
        for scope in ("staging","production","combined_lab","",None):
            with self.subTest(scope=scope),self.assertRaises(ValueError):
                verify_preferred_lab_profile(self.root,**{**args,"scope":scope})

    def test_preferred_lab_denies_legacy_or_unknown_profile(self):
        args=self.preferred_lab_fixture()
        for profile in ("debian-openssl","wolfi-node22","",None):
            with self.subTest(profile=profile),self.assertRaises(ValueError):
                verify_preferred_lab_profile(self.root,**{**args,"profile":profile})

    def test_preferred_lab_denies_wrong_manifest_pin(self):
        args=self.preferred_lab_fixture()
        for pin in ("f"*64,"",None):
            with self.subTest(pin=pin),self.assertRaises(ValueError):
                verify_preferred_lab_profile(self.root,**{**args,"manifest_sha256":pin})

    def test_preferred_lab_denies_wrong_source_or_pair(self):
        args=self.preferred_lab_fixture()
        for key,value in (("commit","f"*40),("api",self.web),("web",self.api)):
            with self.subTest(key=key),self.assertRaises(ValueError):
                verify_preferred_lab_profile(self.root,**{**args,key:value})

    def test_preferred_lab_denies_evidence_substitution(self):
        args=self.preferred_lab_fixture()
        self.put("paired-api/native-evidence.json","substituted evidence")
        with self.assertRaises(ValueError):
            verify_preferred_lab_profile(self.root,**args)

    def test_preferred_lab_denies_authority_mutation_even_with_updated_pin(self):
        args=self.preferred_lab_fixture()
        manifest=json.loads((self.root/"candidate-manifest.json").read_text())
        for key,value in (("production_authorized",True),("release_authorized",True),
                          ("default_runtime_security_gate_replaced",True),
                          ("production_authorized",0)):
            with self.subTest(key=key,value=value):
                self.put("candidate-manifest.json",json.dumps({**manifest,key:value}))
                with self.assertRaises(ValueError):
                    verify_preferred_lab_profile(self.root,**{**args,
                        "manifest_sha256":digest(self.root/"candidate-manifest.json")})
