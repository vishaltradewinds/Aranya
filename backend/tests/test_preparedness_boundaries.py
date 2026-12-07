import unittest
from dataclasses import replace
from app.preparedness_combinatorial import solve
from app.preparedness_wildfire_planner import demo_inputs, plan

class Boundaries(unittest.TestCase):
    def setUp(self):
        self.z,self.c,self.required,self.policy,self.resources,self.scenarios=demo_inputs('central-dry')
    def call(self, **kw):
        args=dict(zones=self.z,candidates=self.c,budget=2200000,required=self.required,policy=self.policy,resources=self.resources,scenarios=self.scenarios,profile='synthetic',evidence_ref='fixture',synthetic=True)
        return plan(**(args|kw))
    def test_non_synthetic_rejected(self):
        for value in (False,0,1,None,'true'):
            with self.subTest(value=value), self.assertRaises(ValueError): self.call(synthetic=value)
    def test_base_solver_non_synthetic_rejected(self):
        with self.assertRaises(ValueError): solve(self.z,self.c,2200000,self.required,synthetic=False)
    def test_graph_bound(self):
        with self.assertRaises(ValueError): self.call(policy=replace(self.policy,sites=tuple(str(i) for i in range(201))))
    def test_infeasible_authority_flags(self):
        r=self.call(budget=0)
        self.assertEqual(r['status'],'INFEASIBLE')
        self.assertTrue(r['synthetic'])
        self.assertFalse(any(r[k] for k in ('authorises_dispatch','authorises_procurement','authorises_operations','authorises_conservation_claims')))
