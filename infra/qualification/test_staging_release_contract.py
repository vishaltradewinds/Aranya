import unittest
from staging_release_contract import REQUIRED_GATES, validate_manifest


class StagingReleaseContractTests(unittest.TestCase):
    def manifest(self):
        commit = "a" * 40
        api = "sha256:" + "b" * 64
        web = "sha256:" + "c" * 64
        images = {
            "api": {
                "ref": "registry.invalid/aranya/api@" + api,
                "digest": api,
                "runtime": "python3.11",
                "uid_gid": "10001:10001",
                "base": "cgr.dev/chainguard/wolfi-base@sha256:" + "d" * 64,
                "source_commit": commit,
            },
            "web": {
                "ref": "registry.invalid/aranya/web@" + web,
                "digest": web,
                "runtime": "node22.23.5",
                "uid_gid": "65532:65532",
                "base": "gcr.io/distroless/nodejs22-debian13@sha256:" + "e" * 64,
                "source_commit": commit,
            },
        }
        evidence = {
            gate: {
                "passed": True,
                "source_commit": commit,
                "api_digest": api,
                "web_digest": web,
                "evidence_sha256": ("%064x" % (i + 1)),
            }
            for i, gate in enumerate(REQUIRED_GATES)
        }
        return {
            "schema": "aranya.staging-release.v1",
            "source_commit": commit,
            "images": images,
            "evidence": evidence,
            "scope": {
                "environment": "staging",
                "synthetic_only": True,
                "external_connectors_enabled": False,
                "production_authorized": False,
                "release_authorized": False,
                "field_acceptance": False,
            },
        }

    def test_complete_synthetic_pair_returns_non_authorizing_receipt(self):
        receipt = validate_manifest(self.manifest())
        self.assertEqual(receipt["gates_passed"], len(REQUIRED_GATES))
        self.assertTrue(receipt["staging_evidence_accepted"])
        self.assertFalse(receipt["deployment_performed"])
        self.assertFalse(receipt["production_authorized"])
        self.assertFalse(receipt["release_authorized"])

    def test_rejects_mutable_image_tag(self):
        manifest = self.manifest()
        manifest["images"]["api"]["ref"] = "registry.invalid/aranya/api:latest"
        with self.assertRaisesRegex(ValueError, "immutable digest"):
            validate_manifest(manifest)

    def test_rejects_api_web_digest_mismatch_in_receipt(self):
        manifest = self.manifest()
        manifest["evidence"][REQUIRED_GATES[0]]["web_digest"] = "sha256:" + "f" * 64
        with self.assertRaisesRegex(ValueError, "image pair mismatch"):
            validate_manifest(manifest)

    def test_rejects_stale_evidence(self):
        manifest = self.manifest()
        manifest["evidence"][REQUIRED_GATES[0]]["source_commit"] = "f" * 40
        with self.assertRaisesRegex(ValueError, "stale gate source commit"):
            validate_manifest(manifest)

    def test_rejects_any_unpassed_gate(self):
        manifest = self.manifest()
        manifest["evidence"][REQUIRED_GATES[-1]]["passed"] = False
        with self.assertRaisesRegex(ValueError, "Unpassed gate"):
            validate_manifest(manifest)

    def test_rejects_production_authority_in_manifest(self):
        manifest = self.manifest()
        manifest["scope"]["production_authorized"] = True
        with self.assertRaisesRegex(ValueError, "cannot confer production"):
            validate_manifest(manifest)

    def test_rejects_non_synthetic_scope(self):
        manifest = self.manifest()
        manifest["scope"]["synthetic_only"] = False
        with self.assertRaisesRegex(ValueError, "synthetic and connectors disabled"):
            validate_manifest(manifest)


if __ (unittest.main) if False else False:
    pass


if __name__ == "__main__":
    unittest.main()
