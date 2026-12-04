"""Shared disposable exact-attestation wildfire write proof; not production mediation.

Run before each corresponding committed synthetic lifecycle transition.
The canonical source is read by the trusted lab assembler. A separate
attestation login approves only its exact row; the writer cannot self-attest.
Every trial ledger insert is rolled back before the original HTTP workflow.
"""
import json
from datetime import datetime,timezone
from hashlib import sha256
from secrets import token_hex
from sqlalchemy import create_engine,text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role
from .wildfire_recovery import _AUTH
from .wildfire_closure import _SOURCE as CLOSURE_SOURCE
from .wildfire_incident import _SOURCE as INCIDENT_SOURCE
from .wildfire_response import _ASSIGNEE,_EXECUTOR
from .lifecycle_read_probe import ORG,UNIT,ACTOR

WRITER='aranya_recovery_writer_probe'
ATTESTER='aranya_recovery_attester_probe'
TABLE='wildfire_synthetic_recovery'
ATTEST='recovery_probe_attestations'
GATE='recovery_probe_authority'
FIELDS=('observation_id','organization_id','unit_id','source_digest','execution_digest',
        'closed_by','assessed_by','assessment_kind','note','assessment_digest','recorded_at','simulated')
INSERT='INSERT INTO public.'+TABLE+' ('+','.join(FIELDS)+') VALUES ('+','.join(':'+k for k in FIELDS)+')'
GRANT=text("UPDATE public.forest_recovery_grants SET active=:active WHERE organization_id=:org AND unit_id=:unit AND user_id=:actor")
SCOPE=dict(org=ORG,unit=UNIT,actor=ACTOR,role='FOREST_SCIENCE')

def prepare(owner,observation_id):
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM public.'+TABLE)==0,'Recovery ledger must be empty')
        require(c.execute(text(_AUTH+' FOR SHARE OF a,g,f,o,u'),SCOPE).first() is not None,'Missing recovery grant')
        source=dict(c.execute(text("""SELECT source_digest,execution_digest,closed_by,closed_at,reason
            FROM public.wildfire_synthetic_closures WHERE observation_id=:id AND organization_id=:org
            AND unit_id=:unit AND simulated AND closed_by<>:actor"""),{**SCOPE,'id':observation_id}).mappings().one())
        kind='BASELINE_REQUIRED'
        note='Rollback-only mediated recovery proof'
        canonical=dict(contract='ARANYA-SYNTHETIC-RECOVERY/1',organization_id=ORG,unit_id=UNIT,
            observation_id=observation_id,closure=source,assessed_by=ACTOR,
            assessment_kind=kind,note=note,simulated=True)
        return dict(observation_id=observation_id,organization_id=ORG,unit_id=UNIT,
            source_digest=source['source_digest'],execution_digest=source['execution_digest'],
            closed_by=source['closed_by'],assessed_by=ACTOR,assessment_kind=kind,note=note,
            assessment_digest=sha256(json.dumps(canonical,sort_keys=True,separators=(',',':'),
                ensure_ascii=False).encode()).hexdigest(),recorded_at=datetime.now(timezone.utc).isoformat(),simulated=True)

CLOSURE_FIELDS=('observation_id','organization_id','unit_id','source_digest','execution_digest',
    'executed_by','outcome','assigned_by','opened_by','closed_by','reason','closed_at','simulated')

def prepare_closure(owner,observation_id):
    scope=dict(org=ORG,unit=UNIT,actor='incident-closer',role='FOREST_SUPERVISOR')
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM public.wildfire_synthetic_closures')==0,'Closure ledger must be empty')
        auth=_AUTH.replace('forest_recovery_grants','forest_closure_grants')
        require(c.execute(text(auth+' FOR SHARE OF a,g,f,o,u'),scope).first() is not None,'Missing closure authority')
        source=dict(c.execute(text(CLOSURE_SOURCE+' FOR UPDATE OF e FOR SHARE OF r,i'),{**scope,'id':observation_id}).mappings().one())
        assignment={k:source[k] for k in ('source_digest','assigned_by','assigned_to','assignment_kind','reason','assigned_at')}
        canonical=dict(contract='ARANYA-SYNTHETIC-EXECUTION/1',organization_id=ORG,
            unit_id=UNIT,observation_id=observation_id,assignment=assignment,
            outcome=source['outcome'],note=source['note'],simulated=True)
        digest=sha256(json.dumps(canonical,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
        require(digest==source['execution_digest'] and source['outcome']=='EXERCISE_COMPLETED','Unqualified execution source')
        return dict(observation_id=observation_id,organization_id=ORG,unit_id=UNIT,
            source_digest=source['source_digest'],execution_digest=digest,executed_by=source['executed_by'],
            outcome=source['outcome'],assigned_by=source['assigned_by'],opened_by=source['opened_by'],
            closed_by=scope['actor'],reason='Rollback-only independent closure proof',
            closed_at=datetime.now(timezone.utc).isoformat(),simulated=True)

INCIDENT_FIELDS=('observation_id','organization_id','unit_id','source_digest','submitted_by',
    'reviewed_by','review_decision','opened_by','opened_at','reason','simulated')
ASSIGN_FIELDS=('observation_id','organization_id','unit_id','source_digest','assigned_by',
    'assigned_to','assignment_kind','reason','assigned_at','simulated')
EXECUTION_FIELDS=('observation_id','organization_id','unit_id','source_digest','executed_by',
    'outcome','note','execution_digest','recorded_at','simulated')

def prepare_incident(owner,observation_id):
    q=dict(org=ORG,unit=UNIT,actor='incident-opener',role='FOREST_SUPERVISOR',id=observation_id)
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM public.wildfire_synthetic_incidents')==0,'Incident ledger not empty')
        require(c.execute(text(_AUTH.replace('forest_recovery_grants','forest_incident_grants')+' FOR SHARE OF a,g,f,o,u'),q).first() is not None,'Missing incident authority')
        source=c.execute(text(INCIDENT_SOURCE+' FOR UPDATE OF o FOR SHARE OF d'),q).mappings().one()
        require(source['payload_sha256']==source['source_digest'],'Review digest mismatch')
        return dict(observation_id=observation_id,organization_id=ORG,unit_id=UNIT,
            source_digest=source['source_digest'],submitted_by=source['submitted_by'],
            reviewed_by=source['reviewed_by'],review_decision=source['decision'],opened_by=q['actor'],
            opened_at=datetime.now(timezone.utc).isoformat(),reason='Rollback-only opening proof',simulated=True)

def prepare_assignment(owner,observation_id):
    q=dict(org=ORG,unit=UNIT,actor='reviewer',role='FOREST_SUPERVISOR',id=observation_id,assignee='field')
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM public.wildfire_synthetic_responses')==0,'Response ledger not empty')
        require(c.execute(text(_AUTH.replace('forest_recovery_grants','forest_response_grants')+' FOR SHARE OF a,g,f,o,u'),q).first() is not None,'Missing coordinator authority')
        require(c.execute(text(_ASSIGNEE+' FOR SHARE OF g,u'),q).first() is not None,'Missing assignee authority')
        digest=c.execute(text("""SELECT source_digest FROM public.wildfire_synthetic_incidents
            WHERE observation_id=:id AND organization_id=:org AND unit_id=:unit AND simulated FOR UPDATE"""),q).scalar_one()
        return dict(observation_id=observation_id,organization_id=ORG,unit_id=UNIT,source_digest=digest,
            assigned_by=q['actor'],assigned_to=q['assignee'],assignment_kind='SYNTHETIC_FIELD_CHECK',
            reason='Rollback-only assignment proof',assigned_at=datetime.now(timezone.utc).isoformat(),simulated=True)

def prepare_execution(owner,observation_id):
    q=dict(org=ORG,unit=UNIT,actor='field',role='FOREST_FIELD',id=observation_id)
    with owner.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM public.wildfire_synthetic_executions')==0,'Execution ledger not empty')
        require(c.execute(text(_EXECUTOR+' FOR SHARE OF g,u,f,o'),q).first() is not None,'Missing executor authority')
        assignment=dict(c.execute(text("""SELECT source_digest,assigned_by,assigned_to,assignment_kind,reason,assigned_at
            FROM public.wildfire_synthetic_responses WHERE observation_id=:id AND organization_id=:org
            AND unit_id=:unit AND assigned_to=:actor AND simulated FOR UPDATE"""),q).mappings().one())
        outcome='EXERCISE_COMPLETED'
        note='Rollback-only execution proof'
        canonical=dict(contract='ARANYA-SYNTHETIC-EXECUTION/1',organization_id=ORG,unit_id=UNIT,
            observation_id=observation_id,assignment=assignment,outcome=outcome,note=note,simulated=True)
        return dict(observation_id=observation_id,organization_id=ORG,unit_id=UNIT,
            source_digest=assignment['source_digest'],executed_by=q['actor'],outcome=outcome,note=note,
            execution_digest=sha256(json.dumps(canonical,sort_keys=True,separators=(',',':'),
                ensure_ascii=False).encode()).hexdigest(),recorded_at=datetime.now(timezone.utc).isoformat(),simulated=True)

# Closed profiles only: no caller-supplied SQL identifiers or authority scope.
def profile(stage):
    if stage=='recovery':
        return (TABLE,FIELDS,'assessed_by',ACTOR,'FOREST_SCIENCE','forest_recovery_grants',
                'wildfire_synthetic_closures','note',prepare,
                ({'assessment_digest':'0'*64},{'source_digest':'0'*64},
                 {'execution_digest':'0'*64},{'assessed_by':'recovery-science-2'},
                 {'note':'Substituted assessment'},{'assessment_kind':'SPECIALIST_REVIEW_REQUIRED'},
                 {'recorded_at':'changed'},{'simulated':False}))
    if stage=='closure':
        return ('wildfire_synthetic_closures',CLOSURE_FIELDS,'closed_by','incident-closer',
                'FOREST_SUPERVISOR','forest_closure_grants','wildfire_synthetic_executions','reason',prepare_closure,
                ({'source_digest':'0'*64},{'execution_digest':'0'*64},{'closed_by':'reviewer'},
                 {'reason':'Substituted closure'},{'outcome':'EXERCISE_UNABLE_TO_COMPLETE'},
                 {'executed_by':'reviewer'},{'assigned_by':'field'},{'opened_by':'field'},
                 {'closed_at':'changed'},{'simulated':False}))
    if stage=='opening':
        return ('wildfire_synthetic_incidents',INCIDENT_FIELDS,'opened_by','incident-opener',
                'FOREST_SUPERVISOR','forest_incident_grants','wildfire_observations','reason',prepare_incident,
                ({'source_digest':'0'*64},{'submitted_by':'reviewer'},{'reviewed_by':'field'},
                 {'opened_by':'reviewer'},{'review_decision':'DISMISSED'},{'reason':'Substituted'},
                 {'opened_at':'changed'},{'simulated':False}))
    if stage=='assignment':
        return ('wildfire_synthetic_responses',ASSIGN_FIELDS,'assigned_by','reviewer',
                'FOREST_SUPERVISOR','forest_response_grants','wildfire_synthetic_incidents','reason',prepare_assignment,
                ({'source_digest':'0'*64},{'assigned_to':'reviewer'},{'assigned_by':'field'},
                 {'assignment_kind':'SYNTHETIC_RESOURCE_REVIEW'},{'reason':'Substituted'},
                 {'assigned_at':'changed'},{'simulated':False}))
    if stage=='execution':
        return ('wildfire_synthetic_executions',EXECUTION_FIELDS,'executed_by','field',
                'FOREST_FIELD','forest_context_grants','wildfire_synthetic_responses','note',prepare_execution,
                ({'source_digest':'0'*64},{'execution_digest':'0'*64},{'executed_by':'reviewer'},
                 {'outcome':'EXERCISE_UNABLE_TO_COMPLETE'},{'note':'Substituted'},
                 {'recorded_at':'changed'},{'simulated':False}))
    raise ValueError('Unsupported mediation stage')

def install(owner,passwords,stage):
    TABLE,FIELDS,actor_column,actor,role,grant,_,_,_,_=profile(stage)
    SCOPE=dict(org=ORG,unit=UNIT,actor=actor,role=role)
    scope=f"organization_id='{ORG}' AND unit_id='{UNIT}' AND {actor_column}='{actor}' AND simulated"
    with owner.begin() as c:
        identity(c)
        require(scalar(c,"SELECT NOT relrowsecurity FROM pg_class WHERE oid=to_regclass(:t)",{"t":"public."+TABLE}),'Existing RLS')
        require(scalar(c,"SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename=:t",{'t':TABLE})==0,'Existing policy')
        require(scalar(c,"SELECT to_regclass('public.recovery_probe_attestations') IS NULL"),'Attestation table exists')
        require(scalar(c,"SELECT to_regprocedure('public.recovery_probe_authority()') IS NULL"),'Authority function exists')
        for role,password in passwords.items():
            require(role in (WRITER,ATTESTER) and len(password)==48 and all(x in '0123456789abcdef' for x in password),'Invalid fixture credential')
            require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:r',{'r':role})==0,'Role exists')
            c.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.exec_driver_sql(f'GRANT CONNECT ON DATABASE aranya_lab TO {role}')
            c.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {role}')
        c.exec_driver_sql(f'CREATE TABLE public.{ATTEST} (LIKE public.{TABLE} INCLUDING CONSTRAINTS INCLUDING INDEXES)')
        c.exec_driver_sql(f'REVOKE ALL ON public.{ATTEST} FROM PUBLIC')
        c.exec_driver_sql(f'ALTER TABLE public.{ATTEST} ENABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'GRANT SELECT ON public.{ATTEST} TO {WRITER},{ATTESTER}')
        c.exec_driver_sql(f'GRANT INSERT ON public.{ATTEST} TO {ATTESTER}')
        c.exec_driver_sql(f'CREATE POLICY recovery_probe_attest_read ON public.{ATTEST} FOR SELECT TO {WRITER},{ATTESTER} USING ({scope})')
        c.exec_driver_sql(f'CREATE POLICY recovery_probe_attest_insert ON public.{ATTEST} FOR INSERT TO {ATTESTER} WITH CHECK ({scope})')
        # Closed fixture literals only. Reuse the real authorization predicates
        # with explicit schema qualification and hold authority rows until commit.
        def bind_query(query,params):
            for table in set((grant,'forest_context_grants','forest_units','organizations','users')):
                query=query.replace(' '+table+' ',' public.'+table+' ')
            for name,value in params.items():
                query=query.replace(':'+name,"'"+value+"'")
            return query
        query=bind_query(_EXECUTOR if stage=='execution' else _AUTH.replace('forest_recovery_grants',grant),SCOPE)
        locks='g,f,o,u' if stage=='execution' else 'a,g,f,o,u'
        extra=''
        if stage=='assignment':
            assignee=bind_query(_ASSIGNEE,{**SCOPE,'assignee':'field'})
            extra=f'IF NOT FOUND THEN RETURN false; END IF; PERFORM 1 FROM ({assignee} FOR SHARE OF g,u) AS eligible;'
        c.exec_driver_sql(f"""CREATE FUNCTION public.{GATE}() RETURNS boolean
            LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path=pg_catalog AS $$
            BEGIN PERFORM 1 FROM ({query} FOR SHARE OF {locks}) AS authorized;
            {extra} RETURN FOUND; END; $$""")
        c.exec_driver_sql(f'REVOKE ALL ON FUNCTION public.{GATE}() FROM PUBLIC')
        c.exec_driver_sql(f'GRANT EXECUTE ON FUNCTION public.{GATE}() TO {WRITER}')
        c.exec_driver_sql(f'ALTER TABLE public.{TABLE} ENABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'GRANT SELECT,INSERT ON public.{TABLE} TO {WRITER}')
        c.exec_driver_sql(f'CREATE POLICY recovery_probe_read ON public.{TABLE} FOR SELECT TO {WRITER} USING ({scope} AND public.{GATE}())')
        exact=' AND '.join(f'a.{field}={TABLE}.{field}' for field in FIELDS)
        c.exec_driver_sql(f"""CREATE POLICY recovery_probe_insert ON public.{TABLE} FOR INSERT TO {WRITER}
            WITH CHECK ({scope} AND public.{GATE}() AND EXISTS
            (SELECT 1 FROM public.{ATTEST} a WHERE {exact}))""")

def denied(c,row,INSERT):
    sp=c.begin_nested()
    try:
        c.execute(text(INSERT),row)
    except DBAPIError as exc:
        sp.rollback()
        require(getattr(exc.orig,'sqlstate',None)=='42501','Unexpected write rejection')
    else:
        sp.rollback()
        raise RuntimeError('Unauthorized recovery insert accepted')

def cleanup(owner,stage):
    TABLE=profile(stage)[0]
    with owner.begin() as c:
        identity(c)
        c.exec_driver_sql(f'DROP POLICY recovery_probe_insert ON public.{TABLE}')
        c.exec_driver_sql(f'DROP POLICY recovery_probe_read ON public.{TABLE}')
        c.exec_driver_sql(f'ALTER TABLE public.{TABLE} DISABLE ROW LEVEL SECURITY')
        c.exec_driver_sql(f'DROP TABLE public.{ATTEST}')
        c.exec_driver_sql(f'DROP FUNCTION public.{GATE}()')
        for role in (WRITER,ATTESTER):
            c.exec_driver_sql(f'DROP OWNED BY {role}')
            c.exec_driver_sql(f'DROP ROLE {role}')
            require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:r',{'r':role})==0,'Role retained')
        require(scalar(c,'SELECT count(*) FROM public.'+TABLE)==0,'Trial insert retained')

def evidence_packet(owner,stage,row):
    """Read canonical source for a disposable verification packet."""
    stages=('opening','assignment','execution','closure','recovery')
    index=stages.index(stage)
    q=dict(id=row['observation_id'],org=ORG,unit=UNIT)
    with owner.begin() as c:
        identity(c)
        observation=dict(c.execute(text("""SELECT id,organization_id,unit_id,submitted_by,kind,observed_at,note,
            payload_sha256,simulated FROM public.wildfire_observations
            WHERE id=:id AND organization_id=:org AND unit_id=:unit"""),q).mappings().one())
        review=dict(c.execute(text("""SELECT observation_id,reviewed_by,decision,source_digest
            FROM public.wildfire_review_decisions WHERE observation_id=:id"""),q).mappings().one())
        parents={}
        for parent in stages[:index]:
            table,fields,*_=profile(parent)
            parents[parent]=dict(c.execute(text('SELECT '+','.join(fields)+' FROM public.'+table+
                ' WHERE observation_id=:id AND organization_id=:org AND unit_id=:unit'),q).mappings().one())
    return dict(stage=stage,observation=observation,review=review,parents=parents,row=row)

def committed_packets(owner):
    """Export only the single completed synthetic fixture before browser writes."""
    with owner.begin() as c:
        identity(c)
        observation_id=scalar(c,'SELECT observation_id FROM public.wildfire_synthetic_recovery')
        records={}
        for stage in ('opening','assignment','execution','closure','recovery'):
            table,fields,*_=profile(stage)
            records[stage]=dict(c.execute(text('SELECT '+','.join(fields)+' FROM public.'+table+
                ' WHERE observation_id=:id AND organization_id=:org AND unit_id=:unit'),
                dict(id=observation_id,org=ORG,unit=UNIT)).mappings().one())
    return [evidence_packet(owner,stage,row) for stage,row in records.items()]

def verify_in_child(owner,stage,row):
    # Separate source retrieval from row preparation. Process separation only.
    import subprocess
    import sys
    from pathlib import Path
    packet=evidence_packet(owner,stage,row)
    observation=packet['observation']
    review=packet['review']
    worker=Path(__file__).with_name('lifecycle_verify_worker.py')
    def encode(value):
        return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
    def invoke(value):
        raw=encode(value)
        require(len(raw)<=32768,'Verifier input limit')
        return subprocess.run([sys.executable,'-I','-B',str(worker)],input=raw,stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,env={},timeout=5,check=False)
    result=invoke(packet)
    expected=dict(state='VERIFIED_SYNTHETIC_CHAIN',stage=stage,
        row_sha256=sha256(encode(row)).hexdigest(),evidence_sha256=sha256(encode(packet)).hexdigest(),
        production_authorized=False)
    require(result.returncode==0 and len(result.stdout)<=1024 and json.loads(result.stdout)==expected,
            'Independent consistency receipt mismatch')
    for bad in (
        {**packet,'row':{**row,'source_digest':'0'*64}},
        {**packet,'row':{**row,'simulated':False}},
        {**packet,'observation':{**observation,'note':'Substituted source observation'}},
        {**packet,'review':{**review,'decision':'DISMISSED'}},
    ):
        rejected=invoke(bad)
        require(rejected.returncode!=0 and not rejected.stdout,'Verifier accepted substituted evidence')
    return 5

def probe(owner,observation_id,*,stage='recovery'):
    TABLE,FIELDS,_,actor,role,grant,parent,mutable_field,prepare_row,changes=profile(stage)
    SCOPE=dict(org=ORG,unit=UNIT,actor=actor,role=role)
    INSERT='INSERT INTO public.'+TABLE+' ('+','.join(FIELDS)+') VALUES ('+','.join(':'+k for k in FIELDS)+')'
    GRANT=text(f'UPDATE public.{grant} SET active=:active WHERE organization_id=:org AND unit_id=:unit AND user_id=:actor')
    row=prepare_row(owner,observation_id)
    verifier_checks=verify_in_child(owner,stage,row)
    passwords={role:token_hex(24) for role in (WRITER,ATTESTER)}
    try:
        install(owner,passwords,stage)
    except Exception:
        raise RuntimeError('Recovery mediation fixture setup failed') from None
    engines={}
    checks=0
    try:
        for role,password in passwords.items():
            engines[role]=create_engine(owner.url.set(username=role,password=password),poolclass=NullPool,hide_parameters=True)
        writer,attester=engines[WRITER],engines[ATTESTER]
        with writer.begin() as c:
            check_runtime_role(c)
            require(scalar(c,'SELECT current_user')==WRITER,'Unexpected writer login')
            checks+=1
            denied(c,row,INSERT);checks+=1
            for statement in (f'INSERT INTO public.{ATTEST} SELECT * FROM public.{ATTEST} WHERE false',
                f'UPDATE public.{TABLE} SET {mutable_field}={mutable_field} WHERE false',f'DELETE FROM public.{TABLE} WHERE false',
                f'TRUNCATE public.{TABLE}',f'SELECT * FROM public.{parent}',
                f'UPDATE public.{grant} SET active=false WHERE false','SET ROLE '+ATTESTER):
                expect_sqlstate(c,statement,'42501');checks+=1
        with attester.begin() as c:
            check_runtime_role(c)
            require(scalar(c,'SELECT current_user')==ATTESTER,'Unexpected attester login')
            c.execute(text('INSERT INTO public.'+ATTEST+' ('+','.join(FIELDS)+') VALUES ('+
                ','.join(':'+k for k in FIELDS)+')'),row)
            expect_sqlstate(c,f'INSERT INTO public.{TABLE} SELECT * FROM public.{TABLE} WHERE false','42501')
            checks+=2
        with writer.connect() as c:
            tx=c.begin()
            try:
                for change in changes:
                    denied(c,{**row,**change},INSERT);checks+=1
                require(c.execute(text(INSERT),row).rowcount==1,'Exact attested write failed')
                require(dict(c.execute(text('SELECT * FROM public.'+TABLE)).mappings().one())==row,'Mediated row differs')
                require(c.execute(text(INSERT+' ON CONFLICT DO NOTHING'),row).rowcount==0,'Duplicate replay')
                checks+=3
                with owner.begin() as contender:
                    identity(contender)
                    contender.execute(text("SET LOCAL lock_timeout='500ms'"))
                    expect_sqlstate(contender,f"UPDATE public.{grant} SET active=false WHERE organization_id='{ORG}' AND unit_id='{UNIT}' AND user_id='{actor}'",'55P03')
                    checks+=1
                if stage=='assignment':
                    with owner.begin() as contender:
                        identity(contender)
                        contender.execute(text("SET LOCAL lock_timeout='500ms'"))
                        expect_sqlstate(contender,f"UPDATE public.forest_context_grants SET active=false WHERE organization_id='{ORG}' AND unit_id='{UNIT}' AND user_id='field'",'55P03')
                        checks+=1
            finally:
                tx.rollback()
        with owner.begin() as c:
            identity(c)
            require(c.execute(GRANT,{**SCOPE,'active':False}).rowcount==1,'Revocation failed')
        try:
            with writer.begin() as c:
                denied(c,row,INSERT);checks+=1
        finally:
            with owner.begin() as c:
                identity(c)
                require(c.execute(GRANT,{**SCOPE,'active':True}).rowcount==1,'Restoration failed')
        if stage=='assignment':
            assignee_grant=text('UPDATE public.forest_context_grants SET active=:active WHERE organization_id=:org AND unit_id=:unit AND user_id=\'field\'')
            with owner.begin() as c:
                identity(c)
                require(c.execute(assignee_grant,{**SCOPE,'active':False}).rowcount==1,'Assignee revocation failed')
            try:
                with writer.begin() as c:
                    denied(c,row,INSERT);checks+=1
            finally:
                with owner.begin() as c:
                    identity(c)
                    require(c.execute(assignee_grant,{**SCOPE,'active':True}).rowcount==1,'Assignee restoration failed')
        return dict(**{stage+'_mediated_write_checks':checks},exact_attestation_required=True,
            authority_lock_verified=True,owner_side_evidence_assembly=True,independent_verifier_runtime=False,
            separate_process_verifier_checks=verifier_checks,verifier_os_sandbox=False,
            trial_write_rolled_back=True,production_roles_changed=False)
    finally:
        for engine in engines.values(): engine.dispose()
        cleanup(owner,stage)
