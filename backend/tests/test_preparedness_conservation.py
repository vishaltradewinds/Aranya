import unittest
from dataclasses import replace
from app.preparedness_conservation import Impact, ConservationPolicy, Screen
def demo():
    zones=[Zone('A',5,1),Zone('B',3,1),Zone('C',2,1)]
    def c(i,cost,coverage=(),provides=(),needs=()):
        return Candidate(i,cost*100000,i,coverage,provides,needs,eligible=True)
    options=[c('core',2,provides=('GIS',)),c('cheap-new-tower',3,('A','B','C'),needs=('GIS',)),c('existing-mast',5,('A','B'),needs=('GIS',)),c('existing-patrol-link',2,('C',),needs=('GIS',)),c('sensitive-site-tower',1,('A','B','C'),needs=('GIS',)),c('unassessed-sensor',1,('A','B','C'),needs=('GIS',))]
    def i(cid,fp=0,sites=(),blocked=(),new=False): return Impact(cid,fp,sites,blocked,new,'fictional-reviewed-input',True)
    policy=ConservationPolicy(('west','junction','east','sensitive'),(('west','junction'),('junction','east'),('junction','sensitive')),(('west','east'),),('sensitive',),50,(i('core'),i('cheap-new-tower',30,('junction',),(('junction','east'),),True),i('existing-mast',5,('west',)),i('existing-patrol-link'),i('sensitive-site-tower',20,('sensitive',),new=True)), 'fictional-habitat-graph-v1')
    return zones,options,policy


from app.preparedness_combinatorial import solve, Zone, Candidate

class ConservationTests(unittest.TestCase):
    def setUp(self): self.z,self.c,self.p=demo()
    def run_model(self, budget=900000, policy=None):
        return solve(self.z,self.c,budget,('GIS',),synthetic=True,conservation=policy or self.p)
    def test_reuse_selected(self):
        r=self.run_model(); self.assertEqual(r['selected'],['core','existing-mast','existing-patrol-link']); self.assertEqual(r['new_installations'],0)
    def test_missing_impact(self): self.assertEqual(self.run_model()['excluded_for_impact']['unassessed-sensor'],'MISSING_REVIEWED_IMPACT')
    def test_protected_site(self): self.assertEqual(self.run_model()['excluded_for_impact']['sensitive-site-tower'],'NO_GO_SITE')
    def test_budget_no_relaxation(self): self.assertEqual(self.run_model(800000)['status'],'INFEASIBLE')
    def test_footprint_limit(self): self.assertEqual(self.run_model(policy=replace(self.p,max_footprint_m2=4))['status'],'INFEASIBLE')
    def test_connectivity_screen(self):
        s=Screen(self.p,{c.id for c in self.c}); self.assertIsNone(s.evaluate(['cheap-new-tower']))
    def test_cumulative_links(self):
        p=ConservationPolicy(('A','B','C'),(('A','B'),('B','C'),('A','C')),(('A','C'),),(),100,(Impact('x',0,blocked_links=(('A','C'),),evidence_ref='x',reviewed=True),Impact('y',0,blocked_links=(('B','C'),),evidence_ref='y',reviewed=True)),'synthetic')
        s=Screen(p,{'x','y'}); self.assertIsNotNone(s.evaluate(['x'])); self.assertIsNotNone(s.evaluate(['y'])); self.assertIsNone(s.evaluate(['x','y']))
    def test_cumulative_footprint(self):
        p=replace(self.p,max_footprint_m2=6,impacts=tuple(replace(i,footprint_m2=4,disturbed_sites=('west',)) if i.candidate_id in ('existing-mast','existing-patrol-link') else i for i in self.p.impacts)); self.assertEqual(self.run_model(policy=p)['status'],'INFEASIBLE')
    def test_unreviewed_impact(self):
        p=replace(self.p,impacts=tuple(replace(i,reviewed=False) if i.candidate_id=='existing-mast' else i for i in self.p.impacts)); self.assertEqual(self.run_model(policy=p)['status'],'INFEASIBLE')
    def test_blank_evidence(self):
        p=replace(self.p,impacts=tuple(replace(i,evidence_ref=' ') if i.candidate_id=='existing-mast' else i for i in self.p.impacts)); self.assertEqual(self.run_model(policy=p)['status'],'INFEASIBLE')
    def test_invalid_baseline(self):
        with self.assertRaises(ValueError): self.run_model(policy=replace(self.p,links=()))
    def test_invalid_link(self):
        with self.assertRaises(ValueError): self.run_model(policy=replace(self.p,links=(('west','unknown'),)))
    def test_duplicate_impact(self):
        with self.assertRaises(ValueError): self.run_model(policy=replace(self.p,impacts=self.p.impacts+(self.p.impacts[0],)))
    def test_unlocated_footprint(self):
        p=replace(self.p,impacts=tuple(replace(i,disturbed_sites=()) if i.candidate_id=='existing-mast' else i for i in self.p.impacts)); self.assertEqual(self.run_model(policy=p)['excluded_for_impact']['existing-mast'],'UNLOCATED_FOOTPRINT')
    def test_no_authority(self):
        r=self.run_model(); self.assertFalse(r['authorises_procurement']); self.assertFalse(r['authorises_operations']); self.assertFalse(r['authorises_conservation_claims'])
    def test_footprint_over_cost_tiebreak(self):
        z=[Zone('A',1,1)]; c=[Candidate('cheap',1,'a',('A',),eligible=True),Candidate('reuse',2,'b',('A',),eligible=True)]
        p=ConservationPolicy(('A','B'),(('A','B'),),(('A','B'),),(),10,(Impact('cheap',1,('A',),evidence_ref='s',reviewed=True),Impact('reuse',0,new_installation=False,evidence_ref='s',reviewed=True)),'s')
        self.assertEqual(solve(z,c,2,synthetic=True,conservation=p)['selected'],['reuse'])
