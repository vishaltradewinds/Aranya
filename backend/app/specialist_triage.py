"""Simulation-only specialist triage; no fire prediction or operational action.

The optional local model may select one item from the deterministic review
queue. It cannot add/remove obligations, change evidence, or grant authority.
Never pass real departmental evidence to the provider. No network by default.
"""
import http.client
import json
import re
from threading import BoundedSemaphore
from .evidence_evaluation import verify, _snapshot, _digest

VERSION = 'ARANYA-SPECIALIST-TRIAGE/1'
MODEL = 'gemma3:4b'
MAX_RESPONSE_BYTES = 8192
SOCKET_TIMEOUT_SECONDS = 2
_slots = BoundedSemaphore(1)


def _local_model(candidates):
    # Fixed loopback endpoint, no proxy, redirects, credentials or tools.
    # Only closed review codes leave this component, not raw evidence or IDs.
    payload = json.dumps({
        'model': MODEL, 'stream': False,
        'messages': [
            {'role':'system','content':'Choose exactly one supplied review code. Return only the code. No other text.'},
            {'role':'user','content':json.dumps({'review_codes':candidates})},
        ],
        'options':{'temperature':0,'num_predict':32},
    }, separators=(',',':')).encode()
    conn = http.client.HTTPConnection('127.0.0.1',11434,timeout=SOCKET_TIMEOUT_SECONDS)
    try:
        conn.request('POST','/api/chat',body=payload,headers={'Content-Type':'application/json'})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError('Local model unavailable')
        raw = response.read(MAX_RESPONSE_BYTES+1)
        if len(raw)>MAX_RESPONSE_BYTES:
            raise ValueError('Local model response oversized')
        envelope=json.loads(raw)
        item=envelope.get('message') if isinstance(envelope,dict) else None
        code=item.get('content') if isinstance(item,dict) else None
        if not isinstance(code,str) or not re.fullmatch('[A-Z_]{1,64}',code.strip()):
            raise ValueError('Invalid local model choice')
        return code.strip()
    finally:
        conn.close()


def triage(evidence, report, *, simulation, enable_local_model=False):
    """Reverify source and report; return mandatory review flags unchanged.

    The default output is entirely deterministic. Optional model output is
    nonbinding and never enters the verified advisory receipt or task ledger.
    Per-process admission limit is one; no retries. Socket timeout is not a
    guaranteed total inference deadline.
    """
    if simulation is not True:
        raise PermissionError('Specialist triage is simulation-only')
    snapshot=json.loads(_snapshot(evidence))
    verify(snapshot,report)
    inv,quality,review=report['inventory'],report['quality'],report['review']
    queue=[]
    if review['review_counts']['PENDING_INDEPENDENT_REVIEW']:
        queue.append('INDEPENDENT_OBSERVATION_REVIEW')
    if inv['inactive_receipt_count']:
        queue.append('CREDENTIAL_REVIEW')
    if quality['quality_counts']['SUSPECT'] or quality['quality_counts']['INVALID']:
        queue.append('MEASUREMENT_QUALITY_REVIEW')
    if inv['missing_device_roles']:
        queue.append('EVIDENCE_COVERAGE_REVIEW')
    if not quality['measurement_count']:
        queue.append('NUMERIC_EVIDENCE_UNAVAILABLE')
    # Absence of issues is not evidence of safety or an approved method.
    queue.append('SCIENTIFIC_METHOD_NOT_APPROVED')
    model_status='DISABLED'
    suggestion=None
    if enable_local_model is True:
        if not _slots.acquire(blocking=False):
            model_status='FALLBACK_CAPACITY'
        else:
            try:
                choice=_local_model(list(queue))
                if choice not in queue:
                    raise ValueError('Model choice outside approved vocabulary')
                suggestion=choice
                model_status='ADVISORY_CHOICE'
            except (OSError, ValueError, TypeError, http.client.HTTPException):
                model_status='FALLBACK_UNAVAILABLE_OR_INVALID'
            finally:
                _slots.release()
    return {
        'contract':VERSION,'source_manifest_sha256':_digest(snapshot),
        'mandatory_review_codes':queue,'deterministic_first':queue[0],
        'model_status':model_status,'model_suggestion':suggestion,
        'human_authority_required':True,'simulated':True,'danger_score':None,
        'operational_incident':False,'physical_activation_authorized':False,
    }
