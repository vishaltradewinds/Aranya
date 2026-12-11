"""Conservative planning screens. No inference of actual ecological outcomes."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Impact:
    candidate_id: str
    footprint_m2: int
    disturbed_sites: tuple[str, ...] = ()
    blocked_links: tuple[tuple[str, str], ...] = ()
    new_installation: bool = True
    evidence_ref: str = ''
    reviewed: bool = False

@dataclass(frozen=True)
class ConservationPolicy:
    sites: tuple[str, ...]
    links: tuple[tuple[str, str], ...]
    preserve_pairs: tuple[tuple[str, str], ...]
    no_go_sites: tuple[str, ...]
    max_footprint_m2: int
    impacts: tuple[Impact, ...]
    evidence_ref: str


def _id(s): return isinstance(s,str) and bool(s.strip())
def _edge(e):
    if not isinstance(e,(tuple,list)) or len(e)!=2 or not all(map(_id,e)) or e[0]==e[1]:
        raise ValueError('invalid habitat link')
    return tuple(sorted(e))


def connected(sites, links, pairs):
    adj={s:set() for s in sites}
    for a,b in links:
        adj[a].add(b); adj[b].add(a)
    for a,b in pairs:
        seen={a}; stack=[a]
        while stack:
            for n in adj[stack.pop()]-seen:
                seen.add(n);stack.append(n)
        if b not in seen: return False
    return True


class Screen:
    def __init__(self, policy, candidate_ids):
        if not isinstance(policy,ConservationPolicy): raise ValueError('invalid conservation policy')
        self.p=policy; self.sites=set(policy.sites)
        if not self.sites or len(self.sites)!=len(policy.sites) or not all(map(_id,policy.sites)) or not _id(policy.evidence_ref): raise ValueError('invalid habitat evidence')
        if type(policy.max_footprint_m2) is not int or policy.max_footprint_m2<0: raise ValueError('invalid footprint budget')
        self.links={_edge(e) for e in policy.links}; self.pairs={_edge(e) for e in policy.preserve_pairs}
        if not self.pairs or any(not set(e)<=self.sites for e in self.links|self.pairs): raise ValueError('missing or invalid connectivity requirements')
        if not set(policy.no_go_sites)<=self.sites: raise ValueError('unknown exclusion site')
        if not connected(self.sites,self.links,self.pairs): raise ValueError('required connectivity absent from baseline')
        self.impacts={}; self.excluded={}
        for i in policy.impacts:
            if not isinstance(i,Impact) or i.candidate_id not in candidate_ids or i.candidate_id in self.impacts: raise ValueError('invalid impact identity')
            if type(i.footprint_m2) is not int or i.footprint_m2<0 or type(i.new_installation) is not bool or type(i.reviewed) is not bool: raise ValueError('invalid impact')
            if not set(i.disturbed_sites)<=self.sites or not {_edge(e) for e in i.blocked_links}<=self.links: raise ValueError('unknown impact site/link')
            self.impacts[i.candidate_id]=i
        for cid in candidate_ids:
            i=self.impacts.get(cid)
            if i is None or not i.reviewed or not _id(i.evidence_ref): self.excluded[cid]='MISSING_REVIEWED_IMPACT'
            elif set(i.disturbed_sites)&set(policy.no_go_sites): self.excluded[cid]='NO_GO_SITE'
            elif i.footprint_m2 and not i.disturbed_sites: self.excluded[cid]='UNLOCATED_FOOTPRINT'

    def evaluate(self, ids):
        if set(ids)&self.excluded.keys(): return None
        impacts=[self.impacts[cid] for cid in ids]
        footprint=sum(i.footprint_m2 for i in impacts)
        if footprint>self.p.max_footprint_m2: return None
        blocked={_edge(e) for i in impacts for e in i.blocked_links}
        if not connected(self.sites,self.links-blocked,self.pairs): return None
        return footprint,sum(i.new_installation for i in impacts)
