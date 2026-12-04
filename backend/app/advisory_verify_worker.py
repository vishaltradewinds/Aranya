"""Standalone V3 evidence verifier, deliberately no application or DB imports.

Run as an isolated Python child, consuming one bounded stdin JSON document.
No network operations, tools, credentials or statutory authority. A separate
process is not an OS sandbox or independently administered security identity.
"""
import hashlib
import json
import sys

MAX_INPUT = 1048576 + 32768
VERSION = 'ARANYA-EVIDENCE-ADVISORY/3'
DEVICES = ('camera-01', 'gas-01', 'weather-01')
QUALITY = ('SIMULATED_OK', 'SUSPECT', 'INVALID')
REVIEWS = ('PENDING_INDEPENDENT_REVIEW', 'SIMULATED_FIRE_SUPPORTED', 'DISMISSED')


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),
                                    allow_nan=False).encode()).hexdigest()


def reconstruct(evidence):
    if not isinstance(evidence,list) or len(evidence)>100:
        raise ValueError('Evidence limit')
    identities=set()
    active_devices=set()
    inactive=0
    qualities=dict.fromkeys(QUALITY,0)
    reviews=dict.fromkeys(REVIEWS,0)
    for item in evidence:
        key=item['key_id']
        seq=item['sequence']
        device=item['device']
        active=item['credential_active']
        measurements=item['measurements']
        observation=item['observation']
        if (not isinstance(key,str) or not key or type(seq) is not int
                or not 1<=seq<=10000 or (key,seq) in identities
                or device not in DEVICES or type(active) is not bool
                or not isinstance(measurements,list) or len(measurements)>32):
            raise ValueError('Evidence identity')
        identities.add((key,seq))
        active_devices.add(device)
        if not active: inactive+=1
        for measurement in measurements:
            qualities[measurement['quality']]+=1
        if observation is not None:
            reviews[observation['review_status']]+=1
    n=sum(qualities.values())
    count=sum(reviews.values())
    inventory={'receipt_count':len(identities),'observed_device_roles':sorted(active_devices),
               'missing_device_roles':sorted(set(DEVICES)-active_devices),'inactive_receipt_count':inactive}
    quality={'measurement_count':n,'quality_counts':qualities,
             'measurement_state':'NO_NUMERIC_EVIDENCE' if n==0 else (
                 'QUALITY_REVIEW_REQUIRED' if qualities['SUSPECT']+qualities['INVALID'] else 'SYNTHETIC_VALUES_ONLY')}
    review={'observation_count':count,'review_counts':reviews,
            'review_state':'HUMAN_REVIEW_REQUIRED' if reviews['PENDING_INDEPENDENT_REVIEW'] else (
                'SYNTHETIC_REVIEW_RECORDED' if count else 'NO_INJECTED_CANDIDATE')}
    results={'inventory':inventory,'quality':quality,'review':review}
    return {'algorithm':VERSION,'source_manifest_sha256':digest(evidence),
        **results,'confidence':None,'operational_incident':False,'physical_activation_authorized':False,
        'orchestration':{'version':'ARANYA-BOUNDED-ADVISORY/2','mode':'DETERMINISTIC_SIMULATION',
            'completed':['inventory','quality','review','independent_consistency'],
            'dependencies':{'inventory':[],'quality':['inventory'],'review':['inventory'],
                           'independent_consistency':['inventory','quality','review']},
            'worker_output_sha256':{name:digest(value) for name,value in results.items()},
            'external_tools':False,'human_authority_required':True},
        'consistency':'PASSED'}


def main():
    try:
        raw=sys.stdin.buffer.read(MAX_INPUT+1)
        if len(raw)>MAX_INPUT:
            raise ValueError('Input limit')
        data=json.loads(raw)
        if not isinstance(data,dict) or set(data)!={'evidence','report'}:
            raise ValueError('Input shape')
        expected=reconstruct(data['evidence'])
        if digest(expected)!=digest(data['report']):
            raise ValueError('Report mismatch')
        sys.stdout.write(json.dumps({'state':'VERIFIED_SIMULATION','report_sha256':digest(expected)},
                                    separators=(',',':')))
        return 0
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):
        return 1


if __name__=='__main__':
    sys.exit(main())
