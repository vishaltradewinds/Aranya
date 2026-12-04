"""Deterministic advisory agents over already verified synthetic evidence.
No model inference, physical risk score, statutory decision or action execution.
"""
from collections import Counter
from hashlib import sha256
import json

VERSION = 'ARANYA-EVIDENCE-ADVISORY/2'
ORCHESTRATION = 'ARANYA-BOUNDED-ADVISORY/1'
MAX_EVIDENCE_BYTES = 1024 * 1024
MAX_MEASUREMENTS_PER_RECEIPT = 32
DEVICES = ('camera-01', 'gas-01', 'weather-01')
REVIEW_STATES = ('PENDING_INDEPENDENT_REVIEW', 'SIMULATED_FIRE_SUPPORTED', 'DISMISSED')
QUALITIES = ('SIMULATED_OK', 'SUSPECT', 'INVALID')


def _digest(evidence):
    return sha256(json.dumps(evidence,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def _inventory(evidence):
    devices = sorted({row['device'] for row in evidence})
    return {'receipt_count':len(evidence),'observed_device_roles':devices,
            'missing_device_roles':[d for d in DEVICES if d not in devices],
            'inactive_receipt_count':sum(not r['credential_active'] for r in evidence)}


def _quality(evidence):
    quality = Counter(m['quality'] for row in evidence for m in row['measurements'])
    return {'measurement_count':sum(quality.values()),'quality_counts':{q:quality[q] for q in QUALITIES},
            'measurement_state':'NO_NUMERIC_EVIDENCE' if not quality else 'QUALITY_REVIEW_REQUIRED' if quality['SUSPECT'] or quality['INVALID'] else 'SYNTHETIC_VALUES_ONLY'}


def _review(evidence):
    reviews=Counter(r['observation']['review_status'] for r in evidence if r['observation'] is not None)
    return {'observation_count':sum(reviews.values()),'review_counts':{s:reviews[s] for s in REVIEW_STATES},
            'review_state':'HUMAN_REVIEW_REQUIRED' if reviews[REVIEW_STATES[0]] else 'SYNTHETIC_REVIEW_RECORDED' if reviews else 'NO_INJECTED_CANDIDATE'}


def _snapshot(evidence):
    """Only bounded JSON evidence; no caller-supplied tools or instructions."""
    if not isinstance(evidence, list) or len(evidence) > 100:
        raise ValueError('Evidence limit exceeded')
    try:
        for row in evidence:
            if (not isinstance(row, dict)
                    or not isinstance(row.get('measurements'), list)
                    or len(row['measurements']) > MAX_MEASUREMENTS_PER_RECEIPT
                    or not isinstance(row.get('key_id'), str) or not row['key_id']
                    or type(row.get('sequence')) is not int
                    or not 1 <= row['sequence'] <= 10000
                    or row.get('device') not in DEVICES
                    or type(row.get('credential_active')) is not bool
                    or 'observation' not in row):
                raise ValueError('Invalid advisory evidence structure')
        raw = json.dumps(evidence, sort_keys=True, separators=(',', ':'), allow_nan=False)
        if len(raw.encode()) > MAX_EVIDENCE_BYTES:
            raise ValueError('Evidence byte limit exceeded')
        return raw
    except (TypeError, KeyError, RecursionError, OverflowError) as exc:
        raise ValueError('Invalid advisory evidence') from exc


def _trace():
    return {'version': ORCHESTRATION, 'mode': 'DETERMINISTIC_SIMULATION',
            'completed': ['inventory', 'quality', 'review', 'independent_consistency'],
            'external_tools': False, 'human_authority_required': True}


def evaluate(evidence):
    """Fixed bounded worker plan; isolated snapshots and mandatory verification.

    No retries, autonomous writes, external model calls or actionable partial
    results. All workers depend on the same immutable source snapshot.
    """
    snapshot = _snapshot(evidence)
    manifest = _digest(json.loads(snapshot))
    report = {'algorithm': VERSION, 'source_manifest_sha256': manifest,
              'confidence': None, 'operational_incident': False,
              'physical_activation_authorized': False}
    try:
        for name, worker in (('inventory', _inventory), ('quality', _quality), ('review', _review)):
            worker_input = json.loads(snapshot)
            report[name] = worker(worker_input)
            if _snapshot(worker_input) != snapshot:
                raise ValueError('Advisory worker mutated source evidence')
        # The verifier gets a separate source copy, never a worker-owned object.
        report['orchestration'] = _trace()
        verify(json.loads(snapshot), report)
    except Exception as exc:
        raise ValueError('Advisory orchestration failed; no partial result') from exc
    return {**report, 'consistency': 'PASSED'}


def verify(evidence, report):
    """Reconcile worker results by independent single-pass accumulation."""
    ids=set(); roles=set(); inactive=0; q={k:0 for k in QUALITIES}; r={k:0 for k in REVIEW_STATES}
    for row in evidence:
        identity=(row['key_id'],row['sequence'])
        if identity in ids or row['device'] not in DEVICES or type(row['credential_active']) is not bool:
            raise ValueError('Invalid advisory evidence identity')
        ids.add(identity);roles.add(row['device']);inactive+=int(not row['credential_active'])
        for m in row['measurements']:
            if m['quality'] not in q: raise ValueError('Unknown measurement quality')
            q[m['quality']]+=1
        if row['observation'] is not None:
            state=row['observation']['review_status']
            if state not in r: raise ValueError('Unknown review state')
            r[state]+=1
    expected_inventory={'receipt_count':len(ids),'observed_device_roles':sorted(roles),'missing_device_roles':sorted(set(DEVICES)-roles),'inactive_receipt_count':inactive}
    expected_quality={'measurement_count':sum(q.values()),'quality_counts':q,'measurement_state':('NO_NUMERIC_EVIDENCE' if sum(q.values())==0 else 'QUALITY_REVIEW_REQUIRED' if q['SUSPECT']+q['INVALID']>0 else 'SYNTHETIC_VALUES_ONLY')}
    expected_review={'observation_count':sum(r.values()),'review_counts':r,'review_state':('HUMAN_REVIEW_REQUIRED' if r['PENDING_INDEPENDENT_REVIEW'] else 'SYNTHETIC_REVIEW_RECORDED' if sum(r.values()) else 'NO_INJECTED_CANDIDATE')}
    if (report['algorithm']!=VERSION or report.get('orchestration')!=_trace()
            or report['source_manifest_sha256']!=_digest(evidence)
            or report['inventory']!=expected_inventory or report['quality']!=expected_quality or report['review']!=expected_review
            or report['confidence'] is not None or report['operational_incident'] is not False or report['physical_activation_authorized'] is not False):
        raise ValueError('Advisory consistency failure')
