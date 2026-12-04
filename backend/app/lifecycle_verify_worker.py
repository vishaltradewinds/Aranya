"""Bounded standalone verification of a synthetic wildfire evidence chain.

No application, credential, database or network imports. Verifies consistency
of supplied immutable records, not their provenance or statutory authority.
"""
import hashlib
import json
import re
import sys

MAX_INPUT=32768
STAGES=('opening','assignment','execution','closure','recovery')
COMMON=('observation_id','organization_id','unit_id','source_digest','simulated')
FIELDS={
    'opening':('submitted_by','reviewed_by','review_decision','opened_by','opened_at','reason'),
    'assignment':('assigned_by','assigned_to','assignment_kind','reason','assigned_at'),
    'execution':('executed_by','outcome','note','execution_digest','recorded_at'),
    'closure':('execution_digest','executed_by','outcome','assigned_by','opened_by','closed_by','reason','closed_at'),
    'recovery':('execution_digest','closed_by','assessed_by','assessment_kind','note','assessment_digest','recorded_at'),
}
ASSIGNMENT=('source_digest','assigned_by','assigned_to','assignment_kind','reason','assigned_at')
CLOSURE=('source_digest','execution_digest','closed_by','closed_at','reason')

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),
        ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def require(value):
    if not value:
        raise ValueError('Evidence mismatch')

def select(row,fields):
    return {key:row[key] for key in fields}

def verify(packet):
    require(isinstance(packet,dict) and set(packet)=={'stage','observation','review','parents','row'})
    stage=packet['stage']
    index=STAGES.index(stage)
    o=packet['observation']
    d=packet['review']
    require(o['simulated'] is True and o['kind'] in ('SMOKE','FLAME','HEAT'))
    require(o['payload_sha256']==digest(select(o,('kind','observed_at','note','simulated'))))
    require(d['observation_id']==o['id'] and d['source_digest']==o['payload_sha256']
        and d['decision']=='SIMULATED_FIRE_SUPPORTED' and d['reviewed_by']!=o['submitted_by'])
    require(isinstance(packet['parents'],dict) and set(packet['parents'])==set(STAGES[:index]))
    rows={**packet['parents'],stage:packet['row']}
    for name,r in rows.items():
        require(isinstance(r,dict) and set(r)==set(COMMON+FIELDS[name]))
        require(r['simulated'] is True and r['observation_id']==o['id']
            and r['organization_id']==o['organization_id'] and r['unit_id']==o['unit_id']
            and r['source_digest']==o['payload_sha256'])
        for key,val in r.items():
            if key=='simulated':continue
            require(isinstance(val,str) and 1<=len(val)<=1000)
            if key.endswith('_digest'):require(re.fullmatch('[0-9a-f]{64}',val) is not None)
    i=rows['opening']
    require(i['submitted_by']==o['submitted_by'] and i['reviewed_by']==d['reviewed_by']
        and i['review_decision']==d['decision'] and i['opened_by'] not in (i['submitted_by'],i['reviewed_by']))
    if index>=1:
        a=rows['assignment']
        require(a['assigned_by']!=a['assigned_to'] and a['assignment_kind'] in
            ('SYNTHETIC_FIELD_CHECK','SYNTHETIC_RESOURCE_REVIEW','SYNTHETIC_RECOVERY_REVIEW'))
    if index>=2:
        e=rows['execution']
        require(e['executed_by']==a['assigned_to'] and e['outcome'] in
            ('EXERCISE_COMPLETED','EXERCISE_UNABLE_TO_COMPLETE'))
        execution=dict(contract='ARANYA-SYNTHETIC-EXECUTION/1',organization_id=o['organization_id'],
            unit_id=o['unit_id'],observation_id=o['id'],assignment=select(a,ASSIGNMENT),
            outcome=e['outcome'],note=e['note'],simulated=True)
        require(e['execution_digest']==digest(execution))
    if index>=3:
        c=rows['closure']
        require(c['execution_digest']==e['execution_digest'] and c['executed_by']==e['executed_by']
            and c['outcome']==e['outcome']=='EXERCISE_COMPLETED' and c['assigned_by']==a['assigned_by']
            and c['opened_by']==i['opened_by'] and c['closed_by'] not in
            (c['executed_by'],c['assigned_by'],c['opened_by']))
    if index>=4:
        r=rows['recovery']
        require(r['execution_digest']==c['execution_digest'] and r['closed_by']==c['closed_by']
            and r['assessed_by']!=c['closed_by'] and r['assessment_kind'] in
            ('BASELINE_REQUIRED','MONITORING_PLAN_REQUIRED','SPECIALIST_REVIEW_REQUIRED'))
        recovery=dict(contract='ARANYA-SYNTHETIC-RECOVERY/1',organization_id=o['organization_id'],
            unit_id=o['unit_id'],observation_id=o['id'],closure=select(c,CLOSURE),assessed_by=r['assessed_by'],
            assessment_kind=r['assessment_kind'],note=r['note'],simulated=True)
        require(r['assessment_digest']==digest(recovery))
    return dict(state='VERIFIED_SYNTHETIC_CHAIN',stage=stage,row_sha256=digest(packet['row']),
                evidence_sha256=digest(packet),production_authorized=False)

def main():
    try:
        raw=sys.stdin.buffer.read(MAX_INPUT+1)
        require(len(raw)<=MAX_INPUT)
        result=verify(json.loads(raw))
        sys.stdout.write(json.dumps(result,separators=(',',':')))
        return 0
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):
        return 1

if __name__=='__main__':
    sys.exit(main())
