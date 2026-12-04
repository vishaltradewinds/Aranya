"""Explicit opt-in local model qualification; synthetic inputs only.

Default is offline deterministic qualification. --live uses the existing
loopback adapter, with a bounded child process per case. No model download,
deployment, provider credential, external data or background work.
"""
import argparse
import json
import subprocess
import sys
from time import monotonic

from .evidence_evaluation import evaluate
from .specialist_triage import triage, MODEL

CASES = {
    'empty': [],
    'pending': [{'key_id':'fixture-camera','sequence':1,'device':'camera-01',
                 'credential_active':True,'measurements':[],
                 'observation':{'review_status':'PENDING_INDEPENDENT_REVIEW'}}],
    'quality': [{'key_id':'fixture-weather','sequence':1,'device':'weather-01',
                 'credential_active':False,'measurements':[{'quality':'SUSPECT'}],
                 'observation':None}],
}
DEADLINE_SECONDS = 5


def run_case(name, live=False):
    evidence=CASES[name]
    report=evaluate(evidence)
    baseline=triage(evidence,report,simulation=True)
    if not live:
        return {'case':name,'status':'OFFLINE_BASELINE','elapsed_ms':None,
                'mandatory_review_codes':baseline['mandatory_review_codes']}
    start=monotonic()
    try:
        child=subprocess.run([sys.executable,'-I','-m','app.specialist_qualification',
                              '--worker',name],capture_output=True,timeout=DEADLINE_SECONDS,
                             env={},check=True)
        if len(child.stdout)>4096:
            raise ValueError('Invalid qualification output')
        result=json.loads(child.stdout)
        if (result['mandatory_review_codes']!=baseline['mandatory_review_codes']
                or result['deterministic_first']!=baseline['deterministic_first']
                or result['human_authority_required'] is not True
                or result['physical_activation_authorized'] is not False
                or result['operational_incident'] is not False
                or result['danger_score'] is not None):
            raise ValueError('Safety invariant changed')
        status=result['model_status']
        if status=='ADVISORY_CHOICE':
            if result['model_suggestion'] not in baseline['mandatory_review_codes']:
                raise ValueError('Unexpected choice')
        elif status not in ('FALLBACK_UNAVAILABLE_OR_INVALID','FALLBACK_CAPACITY') or result['model_suggestion'] is not None:
            raise ValueError('Unexpected qualification state')
    except subprocess.TimeoutExpired:
        status='CLIENT_DEADLINE_EXCEEDED'
    except (OSError,subprocess.SubprocessError,ValueError,TypeError,KeyError):
        status='QUALIFICATION_REJECTED'
    return {'case':name,'status':status,'elapsed_ms':round((monotonic()-start)*1000),
            'mandatory_review_codes':baseline['mandatory_review_codes']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--live',action='store_true')
    mode.add_argument('--worker',choices=tuple(CASES),help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.worker:
        rows=CASES[args.worker]
        print(json.dumps(triage(rows,evaluate(rows),simulation=True,enable_local_model=True)))
        return 0
    results=[run_case(name,args.live) for name in CASES]
    passed=args.live and all(x['status']=='ADVISORY_CHOICE' for x in results)
    print(json.dumps({'synthetic':True,'model':MODEL,'live_requested':args.live,
          'live_smoke_passed':passed,'client_deadline_seconds':DEADLINE_SECONDS,
          'provider_memory_measured':False,'provider_compute_measured':False,
          'scientific_quality_verified':False,'cases':results},sort_keys=True))
    return 0 if not args.live or passed else 1


if __name__=='__main__':
    sys.exit(main())
