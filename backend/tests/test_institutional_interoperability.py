import unittest
from dataclasses import replace
from hashlib import sha256
from app.institutional_interoperability import (
    SOURCES, catalog, prepare_fixture, classify_fixture, MAX_BYTES
)

def fixture(raw=b"fictional observation", **overrides):
    values = dict(source="INT-01", domain="forest", record_type="fire-observation",
                  organization="SYN-org", jurisdiction="SYN-beat",
                  boundary_version="SYN-boundary-v1", policy_version="SYN-policy-v1",
                  reference="SYN-alert", revision=1, supersedes=None,
                  observed_at="2026-01-01T05:30:00+05:30",
                  received_at="2026-01-01T00:01:00Z", simulated=True)
    return prepare_fixture(raw, **{**values, **overrides})

class InstitutionalTests(unittest.TestCase):
    def test_catalog_discovery_only(self):
        items = catalog()["sources"]
        self.assertEqual(len(items), 10)
        self.assertEqual({x["source"] for x in items}, set(SOURCES))
        self.assertTrue(all(x["status"] == "DISCOVERED_NOT_AUTHORIZED" and
                            not x["live_access"] and not x["writeback"] for x in items))
        items[0]["live_access"] = True
        self.assertFalse(catalog()["sources"][0]["live_access"])

    def test_all_nine_source_fixtures(self):
        for key, source in SOURCES.items():
            if source.domain == "exchange":
                continue
            with self.subTest(source=key):
                receipt = fixture(source=key, domain=source.domain, record_type=source.record_type)
                self.assertEqual(classify_fixture(receipt)["status"], "NEW_FIXTURE")

    def test_no_authority(self):
        r = fixture()
        result = classify_fixture(r)
        self.assertEqual(r.payload_sha256, sha256(b"fictional observation").hexdigest())
        self.assertTrue(result["simulated"])
        for key in ("persisted", "official_source_verified", "jurisdiction_verified",
                    "live_access_authorized", "external_transfer_authorized",
                    "writeback_authorized", "production_authorized"):
            self.assertIs(result[key], False)

    def test_exact_replay_retains_original_receipt(self):
        first = fixture()
        again = fixture(received_at="2026-01-01T00:02:00Z")
        result = classify_fixture(again, (first,))
        self.assertEqual(result["status"], "EXACT_REPLAY")
        self.assertEqual(result["matched_receipt_sha256"], first.receipt_sha256)
        self.assertNotEqual(again.receipt_sha256, first.receipt_sha256)

    def test_conflicts_do_not_overwrite(self):
        first = fixture()
        for r in (fixture(b"changed"), fixture(boundary_version="SYN-boundary-v2"),
                  fixture(policy_version="SYN-policy-v2"),
                  fixture(observed_at="2026-01-01T00:00:00Z")):
            self.assertEqual(classify_fixture(r, (first,))["status"], "QUARANTINE_REVISION_CONFLICT")

    def test_missing_reference(self):
        self.assertEqual(classify_fixture(fixture(reference=None))["status"],
                         "QUARANTINE_MISSING_REFERENCE")

    def test_correction_chain(self):
        first = fixture()
        second = fixture(b"correction", revision=2, supersedes=first.receipt_sha256,
                         received_at="2026-01-01T00:02:00Z")
        self.assertEqual(classify_fixture(second, (first,))["status"], "CORRECTION_FIXTURE_REVIEW")
        self.assertEqual(classify_fixture(first, (first, second))["status"], "EXACT_REPLAY")
        self.assertEqual(classify_fixture(second, (first, second))["status"], "EXACT_REPLAY")

    def test_gap_and_bad_predecessor(self):
        first = fixture()
        self.assertEqual(classify_fixture(fixture(revision=3, supersedes=first.receipt_sha256),
                         (first,))["status"], "QUARANTINE_REVISION_GAP")
        self.assertEqual(classify_fixture(fixture(revision=2, supersedes="a"*64),
                         (first,))["status"], "QUARANTINE_PREDECESSOR_CONFLICT")

    def test_backdated_correction(self):
        first = fixture()
        r = fixture(revision=2, supersedes=first.receipt_sha256, received_at="2026-01-01T00:00:00Z")
        self.assertEqual(classify_fixture(r, (first,))["status"], "QUARANTINE_PREDECESSOR_CONFLICT")

    def test_cross_scope_history_denied(self):
        first = fixture()
        for r in (fixture(organization="SYN-other"), fixture(jurisdiction="SYN-other"),
                  fixture(reference="SYN-other"), fixture(source="INT-06", record_type="change-reference")):
            with self.assertRaises(ValueError):
                classify_fixture(r, (first,))

    def test_invalid_history_denied(self):
        r = fixture()
        for h in ([r], (r, r), (replace(r, payload_sha256="bad"),), (r,)*101):
            with self.assertRaises(ValueError):
                classify_fixture(r, h)

    def test_invalid_inputs(self):
        for changes in ({"source":"OTHER"}, {"domain":"economy"}, {"record_type":"other"},
                        {"organization":"real"}, {"jurisdiction":"real"},
                        {"reference":"official"}, {"boundary_version":"real"}, {"policy_version":"real"},
                        {"simulated":False}, {"simulated":1}, {"revision":True}, {"revision":0},
                        {"revision":2}, {"supersedes":"a"*64}, {"observed_at":"2026-01-01"},
                        {"received_at":"2026-01-01T00:00:00"}, {"received_at":"2025-12-31T23:59:00Z"},
                        {"source":"INT-10", "domain":"exchange","record_type":"ecological-reference"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                fixture(**changes)

    def test_raw_bounds(self):
        for raw in (b"", b"x"*(MAX_BYTES+1), "not bytes"):
            with self.assertRaises(ValueError):
                fixture(raw)

if __name__ == "__main__":
    unittest.main()
