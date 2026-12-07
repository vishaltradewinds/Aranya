import unittest
from app.preparedness_combinatorial import Zone,Candidate,solve,demo
class OptimisationTests(unittest.TestCase):
    def setUp(self): self.z=[Zone('a',5,1),Zone('b',2)]
    def test_min_cost(self):
        s=solve(self.z,[Candidate('x',3,'g',('a','b'),eligible=True),Candidate('y',5,'h',('a','b'),eligible=True)],5)
        self.assertEqual(s['selected'],['x'])
    def test_max_coverage(self):
        s=solve(self.z,[Candidate('x',1,'g',('a',),eligible=True),Candidate('y',2,'h',('a','b'),eligible=True)],2)
        self.assertEqual(s['weighted_coverage'],7)
    def test_exclusion_default(self): self.assertEqual(solve(self.z,[Candidate('x',1,'g',('a',))],5)['status'],'INFEASIBLE')
    def test_required_capability(self): self.assertEqual(solve(self.z,[Candidate('x',1,'g',('a',),eligible=True)],5,('GIS',))['status'],'INFEASIBLE')
    def test_needs(self):
        s=solve(self.z,[Candidate('x',1,'g',('a',),needs=('api',),eligible=True),Candidate('adapter',2,'h',provides=('api',),eligible=True)],3)
        self.assertEqual(s['selected'],['adapter','x'])
    def test_dependency(self):
        s=solve(self.z,[Candidate('x',1,'g',('a',),requires=('adapter',),eligible=True),Candidate('adapter',2,'h',eligible=False)],3)
        self.assertEqual(s['status'],'INFEASIBLE')
    def test_incompatibility(self):
        s=solve(self.z,[Candidate('x',1,'g',('a',),excludes=('y',),eligible=True),Candidate('y',1,'h',('b',),eligible=True)],3)
        self.assertEqual(s['selected'],['x'])
    def test_same_group_not_redundant(self):
        self.assertEqual(solve([Zone('a',1,2)],[Candidate('x',1,'g',('a',),eligible=True),Candidate('y',1,'g',('a',),eligible=True)],3)['status'],'INFEASIBLE')
    def test_two_groups(self):
        self.assertEqual(solve([Zone('a',1,2)],[Candidate('x',1,'g',('a',),eligible=True),Candidate('y',1,'h',('a',),eligible=True)],3)['declared_group_counts'],{'a':2})
    def test_deterministic_tie(self):
        c=[Candidate('y',1,'g',('a',),eligible=True),Candidate('x',1,'h',('a',),eligible=True)]
        self.assertEqual(solve(self.z,c,1),solve(self.z,reversed(c),1))
    def test_invalid_budget(self):
        with self.assertRaises(ValueError):solve(self.z,[],True)
    def test_invalid_cost(self):
        with self.assertRaises(ValueError):solve(self.z,[Candidate('x',-1,'g')],1)
    def test_duplicate_ids(self):
        with self.assertRaises(ValueError):solve(self.z,[Candidate('x',1,'g')]*2,1)
    def test_unknown_zone(self):
        with self.assertRaises(ValueError):solve(self.z,[Candidate('x',1,'g',('c',))],1)
    def test_limit(self):
        with self.assertRaises(ValueError):solve(self.z,[Candidate(str(i),1,'g') for i in range(19)],1)
    def test_demo(self):
        z,c,r=demo(); s=solve(z,c,3000000,r,synthetic=True)
        self.assertEqual(s['weighted_coverage'],15);self.assertNotIn('unsupported-camera',s['selected']);self.assertFalse(s['authorises_procurement']);self.assertFalse(s['authorises_operations'])
    def test_required_iterator(self):
        self.assertEqual(solve(self.z,[Candidate("x",1,"g",("a",),eligible=True)],5,iter(["GIS"]))["status"],"INFEASIBLE")
    def test_budget_monotonic(self):
        z,c,r=demo(); results=[solve(z,c,b*100000,r) for b in (15,18,21,24,30)]
        scores=[s.get('weighted_coverage',-1) for s in results];self.assertEqual(scores,sorted(scores))
if __name__=='__main__':unittest.main()
