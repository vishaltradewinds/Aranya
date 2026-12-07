import unittest
from dataclasses import replace
from itertools import combinations, product
from app.preparedness_wildfire_planner import demo, demo_inputs, plan, Resource, Scenario, _matching
from app.preparedness_combinatorial import Zone

class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.z,self.c,self.required,self.p,self.r,self.s=demo_inputs('central-dry')
    def run_plan(self, budget=2200000, **kw):
        args=dict(zones=self.z,candidates=self.c,budget=budget,required=self.required,policy=self.p,resources=self.r,scenarios=self.s,profile='test',evidence_ref='fictional',synthetic=True);args.update(kw)
        return plan(**args)
    def test_underfunded(self): self.assertEqual(self.run_plan(1000000)['status'],'INFEASIBLE')
    def test_optimum(self):
        r=self.run_plan();self.assertEqual(r['cost_inr'],2000000);self.assertEqual(r['scenario_assessment']['worst_case_basis_points'],8000)
    def test_no_go(self):
        r=self.run_plan();self.assertEqual(r['excluded_for_impact']['protected-tower'],'NO_GO_SITE');self.assertNotIn('protected-tower',r['selected'])
    def test_link_loss_propagates(self):
        r=self.run_plan(1400000);s=next(s for s in r['scenario_assessment']['scenarios'] if s['scenario']=='link1-loss');self.assertNotIn('B',s['monitored'])
    def test_shared_core_failure(self): self.assertEqual(self.run_plan(scenarios=self.s+[Scenario('core-loss',('core',),('A','B','C'))])['status'],'INFEASIBLE')
    def test_no_team(self): self.assertEqual(self.run_plan(resources=[])['status'],'INFEASIBLE')
    def test_capacity_not_double_counted(self):
        r=self.run_plan(1400000);s=next(s for s in r['scenario_assessment']['scenarios'] if s['scenario']=='normal');self.assertEqual(len(s['ready']),1)
    def test_critical_priority(self):
        r=demo('community-mosaic',1400000);self.assertTrue(all('A' in s['ready'] for s in r['scenario_assessment']['scenarios']))
    def test_bad_scenario_group(self):
        with self.assertRaises(ValueError):self.run_plan(scenarios=self.s+[Scenario('unknown',('missing',),('A','B','C'))])
    def test_missing_critical(self):
        with self.assertRaises(ValueError):self.run_plan(scenarios=self.s+[Scenario('bad',('core',),('B',))])
    def test_no_normal(self):
        with self.assertRaises(ValueError):self.run_plan(scenarios=self.s[1:])
    def test_no_evidence(self):
        with self.assertRaises(ValueError):self.run_plan(resources=[replace(self.r[0],evidence_ref='')])
    def test_duplicate_resource(self):
        with self.assertRaises(ValueError):self.run_plan(resources=self.r+[self.r[0]])
    def test_cycle(self):
        c=list(self.c);c[0]=replace(c[0],requires=('backhaul-1',));c[1]=replace(c[1],requires=('core',))
        with self.assertRaises(ValueError):self.run_plan(candidates=c)
    def test_deterministic(self): self.assertEqual(self.run_plan(),self.run_plan(candidates=list(reversed(self.c)),resources=list(reversed(self.r)),scenarios=list(reversed(self.s))))
    def test_monotonic(self):
        scores=[self.run_plan(b).get('scenario_assessment',{}).get('worst_case_basis_points',-1) for b in (1000000,1400000,1800000,2200000)];self.assertEqual(scores,sorted(scores))
    def test_authority(self):
        r=self.run_plan();self.assertTrue(r['synthetic']);self.assertTrue(r['planning_only']);self.assertFalse(any(r[k] for k in ('authorises_dispatch','authorises_procurement','authorises_operations','authorises_conservation_claims')))
    def test_weighted_matching_exhaustive(self):
        # Exhaust all 3-zone reachability graphs for two resources; brute-force oracle.
        zones={z.id:z for z in (Zone('a',2),Zone('b',5),Zone('c',3))}; ids=tuple(zones)
        options=[tuple(z for z,bit in zip(ids,bits) if bit) for bits in product((0,1),repeat=3)]
        for x,y in product(options,repeat=2):
            resources=[Resource('x',x,1,'test'),Resource('y',y,1,'test')]
            for mandatory in (set(),{'a'}):
                actual=_matching(zones,{'x','y'},resources,ids,mandatory)
                possible=[{a,b}-{None} for a,b in product((None,*x),(None,*y)) if a is None or b is None or a!=b]
                key=lambda s:(len(s&mandatory),sum(zones[z].weight for z in s))
                self.assertEqual(key(set(actual)),max(map(key,possible)))
    def test_match_reassign(self):
        z={z.id:z for z in (Zone('a',3),Zone('b',2))};a=_matching(z,{'x','y'},[Resource('x',('a','b'),1,'test'),Resource('y',('a',),1,'test')],z,{'a'});self.assertEqual(a,{'a':'y','b':'x'})

