"""Bounded exact portfolio selection; planning only, never dispatch or procurement."""
from dataclasses import dataclass
from itertools import combinations
from .preparedness_conservation import Screen

@dataclass(frozen=True)
class Zone:
    id: str
    weight: int
    min_groups: int = 0

@dataclass(frozen=True)
class Candidate:
    id: str
    cost: int  # total ownership cost, integer rupees, same horizon
    group: str
    covers: tuple[str, ...] = ()
    provides: tuple[str, ...] = ()
    needs: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()
    excludes: tuple[str, ...] = ()
    eligible: bool = False


def solve(zones, candidates, budget, required=(), *, synthetic=True, conservation=None, assessor=None):
    """Maximize weighted covered zones, then minimize cost, then stable IDs.

    A zone is covered when max(1,min_groups) distinct declared failure domains
    are selected. Eligibility, coverage, cost and dependencies are input facts,
    not verified by this solver. With a conservation policy, ecological screens
    are hard constraints and footprint/new installations precede cost in ties.
    Exact enumeration bounded to 18 candidates.
    """
    zones, candidates, required = tuple(zones), tuple(candidates), tuple(required)
    def integer(v, minimum): return type(v) is int and v >= minimum
    def valid_id(v): return isinstance(v, str) and bool(v.strip())
    if not integer(budget,0) or len(candidates)>18 or not zones or len(zones)>200:
        raise ValueError('invalid budget or bounded problem size')
    if synthetic is not True: raise ValueError('synthetic planning only')
    zids={z.id for z in zones}; cids={c.id for c in candidates}
    if len(zids)!=len(zones) or len(cids)!=len(candidates): raise ValueError('duplicate IDs')
    if any(not valid_id(z.id) or not integer(z.weight,1) or not integer(z.min_groups,0) for z in zones): raise ValueError('invalid zone')
    if not all(valid_id(v) for v in required): raise ValueError('invalid capability')
    for c in candidates:
        if not valid_id(c.id) or not valid_id(c.group) or not integer(c.cost,0) or type(c.eligible) is not bool: raise ValueError('invalid candidate')
        if not set(c.covers)<=zids or not (set(c.requires)|set(c.excludes))<=cids or c.id in c.excludes or c.id in c.requires: raise ValueError('invalid reference')
        if not all(valid_id(v) for v in (*c.provides,*c.needs)): raise ValueError('invalid interface')
    screen=Screen(conservation,cids) if conservation is not None else None
    available=sorted((c for c in candidates if c.eligible and (screen is None or c.id not in screen.excluded)),key=lambda c:c.id)
    best=None; feasible=0; examined=0
    for n in range(len(available)+1):
        for subset in combinations(available,n):
            examined+=1
            cost=sum(c.cost for c in subset)
            if cost>budget: continue
            ids=tuple(c.id for c in subset); idset=set(ids)
            if any(not set(c.requires)<=idset or set(c.excludes)&idset for c in subset): continue
            features={f for c in subset for f in c.provides}
            if not set(required)<=features or any(not set(c.needs)<=features for c in subset): continue
            groups={z.id:set() for z in zones}
            for c in subset:
                for z in c.covers: groups[z].add(c.group)
            if any(len(groups[z.id])<z.min_groups for z in zones): continue
            covered=tuple(sorted(z.id for z in zones if len(groups[z.id])>=max(1,z.min_groups)))
            score=sum(z.weight for z in zones if z.id in covered)
            impact=screen.evaluate(ids) if screen else (0,0)
            if impact is None: continue
            feasible+=1
            key=(-score,*impact,cost,len(ids),ids)
            assessment=assessor(subset) if assessor else ((), {})
            if assessment is None:
                feasible-=1
                continue
            priority, details=assessment
            rank=(*priority,*key)
            if best is None or rank<best[0]: best=(rank,key,covered,{z:len(g) for z,g in sorted(groups.items())},details)
    base={'status':'INFEASIBLE' if best is None else 'OPTIMAL_WITHIN_MODEL','synthetic':synthetic,'budget_inr':budget,'examined':examined,'feasible':feasible,'authorises_procurement':False,'authorises_operations':False}
    if screen: base.update(conservation_screened=True, excluded_for_impact=dict(sorted(screen.excluded.items())), habitat_evidence_ref=screen.p.evidence_ref, authorises_conservation_claims=False)
    if best is None: return base
    _,key,covered,groups,details=best
    if assessor: base["scenario_assessment"]=details
    if screen: base.update(footprint_m2=key[1],new_installations=key[2],required_connectivity_preserved=True)
    return base|{'selected':list(key[5]),'cost_inr':key[3],'weighted_coverage':-key[0],'total_weight':sum(z.weight for z in zones),'covered_zones':list(covered),'uncovered_zones':sorted(zids-set(covered)),'declared_group_counts':groups}


def demo():
    """Fictional planning units, costs and compatibility; no vendor or site claims."""
    z=[Zone('A',5,2),Zone('B',4,2),Zone('C',3),Zone('D',2),Zone('E',1)]
    def c(id,lakh,group,coverage=(),provides=(),needs=(),requires=(),eligible=True):
        return Candidate(id,int(lakh*100000),group,coverage,provides,needs,requires,eligible=eligible)
    assets=[c('core',4,'core',provides=('GIS','evidence','offline')),
      c('camera-west',5,'west',('A','B','C'),needs=('ONVIF',)),
      c('camera-east',5,'east',('A','B','D'),needs=('ONVIF',)),
      c('sensor-north',3,'north',('A','B'),needs=('MQTT',)),
      c('sensor-south',2,'south',('C','D'),needs=('MQTT',)),
      c('sensor-remote',3,'remote',('E',),needs=('MQTT',)),
      c('onvif-adapter',1,'core',provides=('ONVIF',),requires=('core',)),
      c('mqtt-adapter',1,'core',provides=('MQTT',),requires=('core',)),
      c('satellite-import',2,'satellite',provides=('satellite-context',),requires=('core',)),
      c('unsupported-camera',1,'unqualified',('A','B','C','D','E'),eligible=False)]
    return z,assets,('GIS','evidence','offline','satellite-context')

if __name__=='__main__':
    import json
    z,c,r=demo()
    print(json.dumps([solve(z,c,b*100000,r,synthetic=True) for b in (12,15,18,21,24,30)],indent=2))
