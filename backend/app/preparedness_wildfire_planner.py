"""Exact, bounded preparedness portfolio planning, not live emergency dispatch.
Reuses the existing portfolio and conservation solver. All inputs are declared,
reviewed planning evidence, not measured performance. No procurement authority.
"""
from dataclasses import dataclass
from fractions import Fraction
from .preparedness_combinatorial import Candidate, Zone, solve
from .preparedness_conservation import ConservationPolicy

@dataclass(frozen=True)
class Resource:
    candidate_id: str
    reachable: tuple[str, ...]
    units: int
    evidence_ref: str

@dataclass(frozen=True)
class Scenario:
    id: str
    failed_groups: tuple[str, ...] = ()
    demand: tuple[str, ...] = ()  # simultaneous one-team planning demands


def _text(v):
    return isinstance(v,str) and bool(v.strip())


def _matching(zones, assets, resources, demand, required):
    """Priority-weighted unit matching; augmenting paths reassign earlier slots.
    All mandatory zones precede optional zones. Matroid greedy is exact for
    additive weights with unit zone demand and independent resource slots.
    """
    slots = { (r.candidate_id,i): set(r.reachable) for r in resources
              if r.candidate_id in assets for i in range(r.units) }
    assigned = {}
    def place(z, seen):
        for slot in sorted(slots):
            if slot in seen or z not in slots[slot]: continue
            seen.add(slot)
            if slot not in assigned or place(assigned[slot],seen):
                assigned[slot]=z
                return True
        return False
    order=sorted(demand,key=lambda z:(z not in required,-zones[z].weight,z))
    for z in order: place(z,set())
    return {z:slot[0] for slot,z in assigned.items()}


def plan(zones,candidates,budget,required,policy,resources,scenarios,*,profile,evidence_ref,synthetic):
    """Maximise worst-case then aggregate covered-and-ready weighted demand.
    Critical zones must have detection and a distinct readiness slot in every
    scenario in which they are demanded. Normal scenario covers all zones.
    Required platform capabilities survive each outage. Detection coverage
    is conditional on surviving declared dependency and interface closure.
    """
    zones,candidates,required,resources,scenarios=map(tuple,(zones,candidates,required,resources,scenarios))
    if not isinstance(policy,ConservationPolicy) or not _text(profile) or not _text(evidence_ref) or synthetic is not True:
        raise ValueError('synthetic planning, conservation policy, profile and evidence required')
    if not 1<=len(zones)<=12 or len(candidates)>14 or not 1<=len(scenarios)<=6:
        raise ValueError('bounded planning dimensions exceeded')
    if len(policy.sites)>200 or len(policy.links)>2000 or len(policy.preserve_pairs)>200 or len(policy.impacts)>14:
        raise ValueError('bounded habitat dimensions exceeded')
    zm={z.id:z for z in zones}; cm={c.id:c for c in candidates}; groups={c.group for c in candidates}
    critical={z.id for z in zones if z.min_groups>0}
    if not critical or not required or len(zm)!=len(zones) or len(cm)!=len(candidates): raise ValueError('mandatory coverage, interfaces and unique IDs required')
    if any(not isinstance(r,Resource) or r.candidate_id not in cm or type(r.units) is not int or not 1<=r.units<=12 or not _text(r.evidence_ref) or not r.reachable or not set(r.reachable)<=zm.keys() for r in resources): raise ValueError('invalid reviewed resource input')
    if len({r.candidate_id for r in resources})!=len(resources) or sum(r.units for r in resources)>24: raise ValueError('duplicate or excessive resource slots')
    if any(not isinstance(s,Scenario) or not _text(s.id) or not set(s.failed_groups)<=groups or not s.demand or not set(s.demand)<=zm.keys() or len(set(s.demand))!=len(s.demand) for s in scenarios): raise ValueError('invalid scenario')
    if len({s.id for s in scenarios})!=len(scenarios) or sum(not s.failed_groups and set(s.demand)==set(zm) for s in scenarios)!=1: raise ValueError('unique scenarios and one full normal scenario required')
    if any(not critical<=set(s.demand) for s in scenarios): raise ValueError('critical zones must be stress-tested in each scenario')
    # Dependencies must not be circular: a circular chain is not an independent path.
    def visit(cid,path):
        if cid in path: raise ValueError('circular asset dependency')
        for d in cm[cid].requires:
            if d not in cm: raise ValueError('unknown dependency')
            visit(d,path|{cid})
    for cid in cm: visit(cid,set())
    def assess(subset):
        results=[]
        for scenario in sorted(scenarios,key=lambda s:s.id):
            active={c.id:c for c in subset if c.group not in scenario.failed_groups}
            while True:
                features={f for c in active.values() for f in c.provides}
                keep={cid:c for cid,c in active.items() if set(c.requires)<=active.keys() and set(c.needs)<=features}
                if keep.keys()==active.keys(): break
                active=keep
            if not set(required)<=features: return None
            monitored=set()
            for z in zones:
                domains={c.group for c in active.values() if z.id in c.covers}
                minimum=max(1,z.min_groups) if not scenario.failed_groups else 1
                if len(domains)>=minimum: monitored.add(z.id)
            if not critical<=monitored: return None
            ready=_matching(zm,active,resources,set(scenario.demand)&monitored,critical)
            if not critical<=ready.keys(): return None
            weight=sum(zm[z].weight for z in ready)
            total=sum(zm[z].weight for z in scenario.demand)
            results.append({'scenario':scenario.id,'failed_groups':list(scenario.failed_groups),'monitored':sorted(monitored),'ready':sorted(ready),'unserved':sorted(set(scenario.demand)-ready.keys()),'readiness_assignment':dict(sorted(ready.items())),'covered_ready_weight':weight,'demand_weight':total,'coverage_basis_points':10000*weight//total})
        # Equal importance to each declared scenario; integer basis points.
        scores=[Fraction(r['covered_ready_weight'],r['demand_weight']) for r in results]
        return (-min(scores),-sum(scores)), {'worst_case_basis_points':int(min(scores)*10000),'scenarios':results}
    out=solve(zones,candidates,budget,required,synthetic=synthetic,conservation=policy,assessor=assess)
    out.update(profile=profile,planning_evidence_ref=evidence_ref,planning_only=True,authorises_dispatch=False,authorises_conservation_claims=False,model='wildfire-preparedness-v1')
    return out


def demo_inputs(profile):
    """Three fictional archetypes; same engine and different declared constraints."""
    from .preparedness_conservation import Impact
    settings={'central-dry':(5,3,2),'steep-remote':(5,4,3),'community-mosaic':(4,5,3)}
    if profile not in settings: raise ValueError('unknown fictional profile')
    w=settings[profile]; zones=[Zone('A',w[0],2),Zone('B',w[1]),Zone('C',w[2])]
    def c(i,cost,group,covers=(),provides=(),needs=(),requires=(),eligible=True):
        return Candidate(i,cost*100000,group,covers,provides,needs,requires,eligible=eligible)
    candidates=[c('core',2,'core',provides=('evidence','prevention','recovery')),c('backhaul-1',1,'link1',provides=('link1',)),c('backhaul-2',2,'link2',provides=('link2',)),c('watch-1',3,'mast1',('A','B'),needs=('link1','evidence')),c('watch-2',4,'mast2',('A','C'),needs=('link2','evidence')),c('team-1',2,'team1'),c('team-2',2,'team2'),c('team-3',2,'team3'),c('extra-watch',2,'mast3',('B','C'),needs=('link2','evidence')),c('protected-tower',1,'mast4',('A','B','C'),needs=('link2','evidence'))]
    policy=ConservationPolicy(('west','east','protected'),(('west','east'),('east','protected')),(('west','east'),),('protected',),20,tuple(Impact(c.id,0 if c.id!='protected-tower' else 10,() if c.id!='protected-tower' else ('protected',),(),c.id=='protected-tower','fictional-review',True) for c in candidates),'fictional-habitat')
    resources=[Resource('team-1',('A','B'),1,'fictional-readiness'),Resource('team-2',('A','C'),1,'fictional-readiness'),Resource('team-3',('B','C'),1,'fictional-readiness')]
    scenarios=[Scenario('normal',(),('A','B','C')),Scenario('link1-loss',('link1',),('A','B','C')),Scenario('team1-loss',('team1',),('A','B','C'))]
    return zones,candidates,('evidence','prevention','recovery'),policy,resources,scenarios

def demo(profile,budget):
    z,c,required,p,r,s=demo_inputs(profile)
    return plan(z,c,budget,required,p,r,s,profile=profile,evidence_ref='fictional-planning-input-v1',synthetic=True)

if __name__=='__main__':
    import json
    print(json.dumps([demo(p,b*100000) for p in ('central-dry','steep-remote','community-mosaic') for b in (10,14,18,22)],indent=2))
