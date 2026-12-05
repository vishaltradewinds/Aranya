"""Internal simulation ledger. Not a route, worker queue or authority grant.

The calling service must assemble scoped evidence on this same transaction
from authoritative signed receipts. Never expose this function to raw client
evidence. The existing assessment endpoint remains read-only.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
import subprocess
import sys
from pathlib import Path

from sqlalchemy import text
from .evidence_evaluation import VERSION, evaluate, verify

_SCOPE = """SELECT 1 FROM forest_asu_set_grants g
JOIN forest_asu_sets s ON (s.organization_id,s.unit_id,s.id)=(g.organization_id,g.unit_id,g.set_id)
JOIN forest_context_grants c ON (c.organization_id,c.unit_id,c.user_id)=(g.organization_id,g.unit_id,g.user_id)
JOIN forest_review_grants r ON (r.organization_id,r.unit_id,r.user_id)=(g.organization_id,g.unit_id,g.user_id)
JOIN forest_spatial_grants p ON (p.organization_id,p.unit_id,p.user_id)=(g.organization_id,g.unit_id,g.user_id)
JOIN forest_units f ON (f.organization_id,f.id)=(g.organization_id,g.unit_id)
JOIN users u ON u.id=g.user_id AND u.organization_id=g.organization_id
JOIN organizations o ON o.id=g.organization_id
WHERE g.organization_id=:org AND g.unit_id=:unit AND g.set_id=:set
AND g.user_id=:actor AND u.role=:role AND o.org_type='FOREST_DEPARTMENT'
AND g.active=true AND s.active=true AND c.active=true AND r.active=true
AND p.active=true AND f.active=true AND u.active=true"""
_KEY = """organization_id=:org AND unit_id=:unit AND set_id=:set AND actor_id=:actor
AND run=:run AND algorithm=:algorithm AND source_sha256=:source"""


def verify_in_subprocess(evidence,report):
    """Require a separately reconstructed digest; no ambient DB/JWT environment."""
    payload=json.dumps({'evidence':evidence,'report':report},sort_keys=True,
                       separators=(',',':'),allow_nan=False).encode()
    if len(payload)>1048576+32768:
        raise ValueError('Independent verifier input limit')
    worker=Path(__file__).resolve().with_name('advisory_verify_worker.py')
    try:
        result=subprocess.run([sys.executable,'-I','-B',str(worker)],input=payload,
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              env={},timeout=5,check=True)
        if len(result.stdout)>256:
            raise ValueError('Independent verifier response limit')
        receipt=json.loads(result.stdout)
        expected=sha256(json.dumps(report,sort_keys=True,separators=(',',':'),
                                   allow_nan=False).encode()).hexdigest()
        if receipt!={'state':'VERIFIED_SIMULATION','report_sha256':expected}:
            raise ValueError('Independent verifier digest mismatch')
    except (OSError,subprocess.SubprocessError,ValueError,TypeError) as exc:
        raise ValueError('Independent verifier unavailable or rejected report') from exc


def record_verified_simulation(connection, principal, unit_id, set_id, run, evidence, *, simulation):
    """Atomic idempotent receipt for a completed verified fixed worker plan.

    The caller owns commit/rollback and the source assembly transaction.
    No retries, side effects outside SQL, network calls or operational actions.
    """
    if (simulation is not True or principal.role.value not in
            ('FOREST_SUPERVISOR', 'FOREST_CONTROL_ROOM')):
        raise PermissionError('Advisory receipt not permitted')
    if not isinstance(run, str) or re.fullmatch(r'[a-z0-9-]{1,20}', run) is None:
        raise ValueError('Invalid simulation run')
    if not connection.in_transaction():
        raise RuntimeError('Explicit transaction required')
    dialect = connection.dialect.name
    if dialect not in ('sqlite', 'postgresql'):
        raise RuntimeError('Unsupported advisory ledger dialect')
    # SQLite callers must obtain the write lock before assembling source evidence.
    if dialect == 'sqlite' and not connection.connection.driver_connection.in_transaction:
        raise RuntimeError('Explicit SQLite transaction required')
    params = dict(org=principal.organization_id, unit=unit_id, set=set_id,
                  actor=principal.user_id, role=principal.role.value, run=run)
    lock = ' FOR SHARE OF g,s,c,r,p,f,u,o' if dialect == 'postgresql' else ''
    if connection.execute(text(_SCOPE + lock), params).first() is None:
        raise PermissionError('Advisory receipt context not found')
    report = evaluate(evidence)
    verify(evidence, report)
    verify_in_subprocess(evidence, report)
    canonical = json.dumps(report, sort_keys=True, separators=(',', ':'), allow_nan=False)
    params.update(algorithm=VERSION, source=report['source_manifest_sha256'],
                  digest=sha256(canonical.encode()).hexdigest(), report=canonical,
                  now=datetime.now(timezone.utc).isoformat())
    inserted = connection.execute(text("""INSERT INTO forest_advisory_runs
        (organization_id,unit_id,set_id,actor_id,run,algorithm,source_sha256,
         report_sha256,report_json,recorded_at,state)
        VALUES (:org,:unit,:set,:actor,:run,:algorithm,:source,:digest,:report,:now,
        'VERIFIED_SIMULATION') ON CONFLICT DO NOTHING"""), params).rowcount
    row = connection.execute(text('SELECT report_sha256,report_json,recorded_at,state FROM forest_advisory_runs WHERE '+_KEY),
                             params).mappings().one()
    if (row['report_sha256'] != params['digest'] or row['report_json'] != canonical
            or row['state'] != 'VERIFIED_SIMULATION'):
        raise ValueError('Advisory receipt conflict')
    return {'inserted': inserted == 1, 'source_sha256': params['source'],
            'report_sha256': row['report_sha256'], 'recorded_at': row['recorded_at'],
            'state': row['state'], 'operational_incident': False,
            'physical_activation_authorized': False}


def record_current_simulation(connection, principal, unit_id, set_id, run, *, simulation):
    """Internal trusted entry point: source rows never come from a request body."""
    from .spatial_assessment import assessment_context, assemble_advisory_evidence
    if simulation is not True or principal.role.value not in (
            'FOREST_SUPERVISOR', 'FOREST_CONTROL_ROOM'):
        raise PermissionError('Advisory receipt not permitted')
    if not isinstance(run, str) or re.fullmatch(r'[a-z0-9-]{1,20}', run) is None:
        raise ValueError('Invalid simulation run')
    if not connection.in_transaction():
        raise RuntimeError('Explicit transaction required')
    dialect = connection.dialect.name
    if dialect == 'postgresql':
        if connection.get_isolation_level() not in ('REPEATABLE READ', 'SERIALIZABLE'):
            raise RuntimeError('Stable PostgreSQL evidence snapshot required')
        lock = ' FOR SHARE'
    elif dialect == 'sqlite':
        if not connection.connection.driver_connection.in_transaction:
            raise RuntimeError('Explicit SQLite transaction required')
        lock = ''
    else:
        raise RuntimeError('Unsupported advisory ledger dialect')
    params = dict(org=principal.organization_id, unit=unit_id, set=set_id,
                  actor=principal.user_id, role=principal.role.value, run=run)
    assessment_context(connection, params, lock)
    evidence = assemble_advisory_evidence(connection, params, lock)
    return record_verified_simulation(connection, principal, unit_id, set_id, run,
                                      evidence, simulation=simulation)
