"""Internal simulation task lifecycle, not an autonomous worker or public API.

One immutable event stream per scoped actor/run. The trusted caller controls
the transaction. There is no external action, background runner or automatic
retry. A completed event can only follow a verified authoritative receipt.
"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from hmac import compare_digest
from secrets import token_hex
import re

from sqlalchemy import text
from .advisory_ledger import _SCOPE, record_current_simulation
from .evidence_evaluation import VERSION

TABLE = 'forest_advisory_task_events'
KEY = ('organization_id=:org AND unit_id=:unit AND set_id=:set '
       'AND actor_id=:actor AND run=:run')
MAX_ATTEMPTS = 3
LEASE_SECONDS = 60


def _now():
    return datetime.now(timezone.utc)


def _scope(c, principal, unit, set_id, run, simulation):
    if simulation is not True or principal.role.value not in (
            'FOREST_SUPERVISOR','FOREST_CONTROL_ROOM'):
        raise PermissionError('Simulation task not permitted')
    if not isinstance(run,str) or not re.fullmatch(r'[a-z0-9-]{1,20}',run):
        raise ValueError('Invalid task run')
    if not c.in_transaction():
        raise RuntimeError('Explicit task transaction required')
    if c.dialect.name == 'postgresql':
        if c.get_isolation_level() not in ('REPEATABLE READ','SERIALIZABLE'):
            raise RuntimeError('Stable PostgreSQL task transaction required')
        lock = ' FOR SHARE OF g,s,c,r,p,f,u,o'
    elif c.dialect.name == 'sqlite':
        if not c.connection.driver_connection.in_transaction:
            raise RuntimeError('Explicit SQLite write transaction required')
        lock = ''
    else:
        raise RuntimeError('Unsupported task database')
    params = dict(org=principal.organization_id,unit=unit,set=set_id,
                  actor=principal.user_id,role=principal.role.value,run=run)
    if c.execute(text(_SCOPE+lock),params).first() is None:
        raise PermissionError('Task context not found')
    return params


def _history(c,p):
    rows = c.execute(text('SELECT * FROM '+TABLE+' WHERE '+KEY+
                          ' ORDER BY event_no'),p).mappings().all()
    previous = None
    for index,row in enumerate(rows,1):
        if row['event_no'] != index:
            raise ValueError('Task history gap')
        state,attempt = row['state'],row['attempt']
        if previous is None:
            valid = state=='QUEUED' and attempt==0
        elif previous['state'] in ('QUEUED','RETRY_READY'):
            valid = state=='RUNNING' and attempt==previous['attempt']+1
        elif previous['state']=='RUNNING':
            valid = attempt==previous['attempt'] and (
                state=='COMPLETED' or (state=='RETRY_READY' and attempt<MAX_ATTEMPTS)
                or (state=='ESCALATED' and attempt==MAX_ATTEMPTS))
        else:
            valid = False
        if not valid or attempt>MAX_ATTEMPTS:
            raise ValueError('Invalid task history')
        previous = row
    return rows


def _latest(c,p):
    rows=_history(c,p)
    return rows[-1] if rows else None


def _append(c,p,prior,state,attempt,*,lease=None,token=None,receipt=None):
    now=_now()
    if prior is not None and now<datetime.fromisoformat(prior['recorded_at']):
        raise ValueError('Task clock moved backwards')
    event=1 if prior is None else prior['event_no']+1
    values=dict(**p,event=event,state=state,attempt=attempt,now=now.isoformat(),
        lease=lease.isoformat() if lease is not None else None,
        token=sha256(token.encode()).hexdigest() if token is not None else None,
        algorithm=VERSION if receipt else None,
        source=receipt['source_sha256'] if receipt else None,
        report=receipt['report_sha256'] if receipt else None)
    inserted=c.execute(text('''INSERT INTO forest_advisory_task_events
        (organization_id,unit_id,set_id,actor_id,run,event_no,state,attempt,
         recorded_at,lease_until,lease_sha256,algorithm,source_sha256,report_sha256)
        VALUES (:org,:unit,:set,:actor,:run,:event,:state,:attempt,:now,:lease,:token,
                :algorithm,:source,:report) ON CONFLICT DO NOTHING'''),values).rowcount
    if inserted!=1:
        raise RuntimeError('Concurrent task transition; reload state')
    return {'state':state,'attempt':attempt,'event_no':event,
            'human_escalation_required':state=='ESCALATED',
            'operational_incident':False,'physical_activation_authorized':False}


def _public(row):
    return {'state':row['state'],'attempt':row['attempt'],'event_no':row['event_no'],
            'human_escalation_required':row['state']=='ESCALATED',
            'operational_incident':False,'physical_activation_authorized':False}


def schedule(c,principal,unit,set_id,run,*,simulation):
    p=_scope(c,principal,unit,set_id,run,simulation)
    prior=_latest(c,p)
    return _public(prior) if prior else _append(c,p,None,'QUEUED',0)


def claim(c,principal,unit,set_id,run,*,simulation):
    p=_scope(c,principal,unit,set_id,run,simulation)
    prior=_latest(c,p)
    if prior is None or prior['state'] not in ('QUEUED','RETRY_READY'):
        raise ValueError('Task is not claimable')
    token=token_hex(32)
    lease=_now()+timedelta(seconds=LEASE_SECONDS)
    result=_append(c,p,prior,'RUNNING',prior['attempt']+1,lease=lease,token=token)
    return {**result,'lease_token':token,'lease_until':lease.isoformat()}


def _running(prior,token):
    if prior is None or prior['state']!='RUNNING':
        raise ValueError('No active task lease')
    if not isinstance(token,str) or not re.fullmatch('[0-9a-f]{64}',token):
        raise PermissionError('Invalid task lease')
    if not compare_digest(sha256(token.encode()).hexdigest(),prior['lease_sha256']):
        raise PermissionError('Invalid task lease')
    if _now()>=datetime.fromisoformat(prior['lease_until']):
        raise ValueError('Task lease expired')


def _failed(c,p,prior):
    state='RETRY_READY' if prior['attempt']<MAX_ATTEMPTS else 'ESCALATED'
    return _append(c,p,prior,state,prior['attempt'])


def fail(c,principal,unit,set_id,run,token,*,simulation):
    p=_scope(c,principal,unit,set_id,run,simulation)
    prior=_latest(c,p)
    _running(prior,token)
    return _failed(c,p,prior)


def recover_expired(c,principal,unit,set_id,run,*,simulation):
    p=_scope(c,principal,unit,set_id,run,simulation)
    prior=_latest(c,p)
    if prior is None or prior['state']!='RUNNING':
        raise ValueError('No active task lease')
    if _now()<datetime.fromisoformat(prior['lease_until']):
        raise ValueError('Task lease is still active')
    return _failed(c,p,prior)


def execute(c,principal,unit,set_id,run,token,*,simulation):
    p=_scope(c,principal,unit,set_id,run,simulation)
    prior=_latest(c,p)
    _running(prior,token)
    # A failed transition must not leave a newly created receipt behind.
    with c.begin_nested():
        receipt=record_current_simulation(c,principal,unit,set_id,run,simulation=simulation)
        if receipt['state']!='VERIFIED_SIMULATION':
            raise ValueError('Unverified task result')
        _running(prior,token)
        result=_append(c,p,prior,'COMPLETED',prior['attempt'],receipt=receipt)
    return {**result,'source_sha256':receipt['source_sha256'],
            'report_sha256':receipt['report_sha256']}


def read_history(c, principal, unit, set_id, run, *, simulation):
    """Read-only actor-scoped history; never expose lease hashes or tokens."""
    if simulation is not True or principal.role.value not in (
            'FOREST_SUPERVISOR','FOREST_CONTROL_ROOM'):
        raise PermissionError('Simulation task not permitted')
    if not isinstance(run,str) or not re.fullmatch(r'[a-z0-9-]{1,20}',run):
        raise ValueError('Invalid task run')
    if not c.in_transaction():
        raise RuntimeError('Explicit read transaction required')
    if c.dialect.name=='postgresql' and c.get_isolation_level() not in ('REPEATABLE READ','SERIALIZABLE'):
        raise RuntimeError('Stable PostgreSQL task snapshot required')
    p=dict(org=principal.organization_id,unit=unit,set=set_id,actor=principal.user_id,
           role=principal.role.value,run=run)
    if c.execute(text(_SCOPE),p).first() is None:
        raise PermissionError('Task context not found')
    events=[]
    for row in _history(c,p):
        if row['state']=='COMPLETED':
            receipt=c.execute(text("""SELECT report_sha256,report_json,state FROM forest_advisory_runs
                WHERE organization_id=:org AND unit_id=:unit AND set_id=:set AND actor_id=:actor
                AND run=:run AND algorithm=:algorithm AND source_sha256=:source"""),
                {**p,'algorithm':row['algorithm'],'source':row['source_sha256']}).mappings().one_or_none()
            if (receipt is None or receipt['state']!='VERIFIED_SIMULATION'
                    or receipt['report_sha256']!=row['report_sha256']
                    or sha256(receipt['report_json'].encode()).hexdigest()!=row['report_sha256']):
                raise ValueError('Task receipt integrity failure')
        events.append({k:row[k] for k in ('event_no','state','attempt','recorded_at',
                        'lease_until','algorithm','source_sha256','report_sha256')})
    return {'contract':'ARANYA-ADVISORY-TASK-HISTORY/1','unit_id':unit,'set_id':set_id,'run':run,
            'state':events[-1]['state'] if events else 'NO_RECORDED_TASK',
            'events':events,'simulated':True,'operational_incident':False,
            'physical_activation_authorized':False}
