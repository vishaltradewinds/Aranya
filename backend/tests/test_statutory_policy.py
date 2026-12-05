from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest
from app.statutory_policy import Assessment, GATES, GROUPS, Phase, Proof, Scope, Snapshot, evaluate

NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)
SCOPE = Scope('org', 'beat', 'dossier', 'a' * 64)
TARGET = Phase.APPROVED_FOR_DEFINED_WORK


def proof(key, **kwargs):
    p = Proof(key, SCOPE, 'evidence', 'issuer', 'verifier', NOW-timedelta(days=1),
              NOW+timedelta(days=1), True)
    return replace(p, **kwargs)


def fixture(target=TARGET, phase=Phase.APPROVAL_PENDING):
    assessments = tuple(Assessment(g, 'NOT_APPLICABLE', 'synthetic determination',
                                   proof('assessment:'+g)) for g in sorted(GROUPS))
    keys = [k for p, ks in GATES.items() if list(Phase).index(p) <= list(Phase).index(target) for k in ks]
    return Snapshot(SCOPE, 'submitter', phase, assessments,
                    tuple(proof(k) for k in keys) + (proof('action:'+target.value, issuer='actor'),))


class TestPolicy(unittest.TestCase):
    def check(self, s, target=TARGET, actor='actor', now=NOW):
        result = evaluate(s, target, actor, now)
        self.assertFalse(result.physical_activation_authorized)
        return result

    def test_valid_synthetic(self):
        self.assertTrue(self.check(fixture()).eligible_for_simulation)

    def test_missing_group(self):
        s = fixture()
        self.assertIn('UNASSESSED:F01', self.check(replace(s, assessments=s.assessments[1:])).reasons)

    def test_unresolved_and_undocumented(self):
        s = fixture()
        for a in (replace(s.assessments[0], disposition='NOT_ASSESSED'), replace(s.assessments[0], reason='')):
            self.assertFalse(self.check(replace(s, assessments=(a,)+s.assessments[1:])).eligible_for_simulation)

    def test_multiple_permits(self):
        s = fixture()
        a = replace(s.assessments[0], disposition='APPLICABLE', requirements=('one','two'))
        s = replace(s, assessments=(a,)+s.assessments[1:], proofs=s.proofs+(proof('permit:F01:one'),))
        self.assertIn('MISSING_OR_INVALID:permit:F01:two', self.check(s).reasons)
        self.assertTrue(self.check(replace(s, proofs=s.proofs+(proof('permit:F01:two'),))).eligible_for_simulation)

    def test_invalid_proof_variants(self):
        s = fixture()
        p = s.proofs[0]
        for bad in (replace(p, verified=False), replace(p, revoked=True), replace(p, valid_until=NOW),
                    replace(p, valid_from=NOW+timedelta(days=1)), replace(p, evidence=''),
                    replace(p, verifier='submitter'), replace(p, verifier=p.issuer),
                    replace(p, scope=replace(SCOPE, organization='other')),
                    replace(p, scope=replace(SCOPE, unit='other')),
                    replace(p, scope=replace(SCOPE, digest='b'*64))):
            with self.subTest(bad=bad):
                self.assertFalse(self.check(replace(s, proofs=(bad,)+s.proofs[1:])).eligible_for_simulation)

    def test_actor_and_self(self):
        self.assertFalse(self.check(fixture(), actor='other').eligible_for_simulation)
        self.assertIn('SELF_APPROVAL', self.check(fixture(), actor='submitter').reasons)

    def test_duplicate_proof_and_group(self):
        s = fixture()
        self.assertFalse(self.check(replace(s, proofs=s.proofs+s.proofs[:1])).eligible_for_simulation)
        self.assertFalse(self.check(replace(s, assessments=s.assessments+s.assessments[:1])).eligible_for_simulation)

    def test_live_always_disabled(self):
        self.assertEqual(self.check(replace(fixture(), simulation=False)).reasons, ('LIVE_DISABLED',))

    def test_phase_and_clock(self):
        s = fixture()
        for phase in (Phase.DRAFT, Phase.SUSPENDED, Phase.RETIRED):
            self.assertFalse(self.check(replace(s, phase=phase)).eligible_for_simulation)
        self.assertFalse(self.check(s, now=NOW.replace(tzinfo=None)).eligible_for_simulation)

    def test_cumulative_gates(self):
        s = fixture(Phase.OPERATION_AUTHORIZED, Phase.SHADOW_MODE)
        self.assertTrue(self.check(s, Phase.OPERATION_AUTHORIZED).eligible_for_simulation)
        for key in ('work_authority', 'inspection', 'trial_authority', 'independent_shadow_acceptance'):
            modified = replace(s, proofs=tuple(p for p in s.proofs if p.key != key))
            self.assertIn('MISSING_OR_INVALID:'+key, self.check(modified, Phase.OPERATION_AUTHORIZED).reasons)


if __name__ == '__main__':
    unittest.main()
