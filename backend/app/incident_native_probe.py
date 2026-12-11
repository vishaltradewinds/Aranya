"""Three-party synthetic incident opening via real HTTP and PostgreSQL.
Runs only in the disposable integrated lab; never grants production authority.
"""
import json
from datetime import datetime,timezone
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
from sqlalchemy import text
from .auth import Principal,Role,issue_token
from .lab_demo import ORG,UNIT,WILD,NoRedirect
from .db_security_probe import identity,require,scalar,expect_sqlstate

ACTOR='incident-opener'

def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test'
            and engine.dialect.name=='postgresql','Disposable incident lab required')
    check_database(engine,managed=True)
    p=dict(org=ORG,unit=UNIT,actor=ACTOR,now=datetime.now(timezone.utc))
    with engine.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM wildfire_synthetic_incidents')==0,'Incident fixture not empty')
        c.execute(text("INSERT INTO users(id,organization_id,name,role,active,created_at) VALUES (:actor,:org,:actor,'FOREST_SUPERVISOR',true,:now)"),p)
        c.execute(text('INSERT INTO forest_context_grants VALUES (:org,:unit,:actor,true)'),p)
        c.execute(text('INSERT INTO forest_incident_grants VALUES (:org,:unit,:actor,true)'),p)
        # Reviewer has the grant for a deliberate separation-of-duty negative test.
        c.execute(text("INSERT INTO forest_incident_grants VALUES (:org,:unit,'reviewer',true)"),p)
    roles={'field':Role.FOREST_FIELD,'reviewer':Role.FOREST_SUPERVISOR,ACTOR:Role.FOREST_SUPERVISOR}
    tokens={u:issue_token(Principal(u,ORG,r),expires_minutes=5) for u,r in roles.items()}
    opener=build_opener(ProxyHandler({}),NoRedirect())
    checks=0
    def call(user,path,want,body):
        nonlocal checks
        req=Request('http://127.0.0.1:8000'+path,data=json.dumps(body).encode(),
                    headers={'Authorization':'Bearer '+tokens[user],'Content-Type':'application/json'})
        try:
            with opener.open(req,timeout=10) as response:
                status=response.status;data=json.loads(response.read(524288))
        except HTTPError as exc:
            status=exc.code;data=None;exc.close()
        require(status==want,'Unexpected synthetic incident HTTP status')
        checks+=1
        return data
    observation=call('field',WILD+'/observations',201,dict(client_event_id='native-incident-opening',
        kind='SMOKE',observed_at='2026-12-04T00:00:00Z',note='Native incident exercise only',simulated=True))
    obs=observation['id']
    digest=observation['payload_sha256']
    path=WILD+'/observations/'+obs
    body=dict(source_digest=digest,reason='Synthetic supervisory opening')
    call(ACTOR,path+'/open-synthetic-incident',404,body)
    call('reviewer',path+'/review',201,dict(source_digest=digest,decision='SIMULATED_FIRE_SUPPORTED',reason='Independent synthetic review'))
    call('reviewer',path+'/open-synthetic-incident',404,body)
    call('field',path+'/open-synthetic-incident',403,body)
    call(ACTOR,path+'/open-synthetic-incident',409,{**body,'source_digest':'0'*64})
    from .recovery_write_probe import probe as probe_lifecycle_write
    try:
        print(json.dumps(probe_lifecycle_write(engine,obs,stage='opening'),sort_keys=True))
    except Exception:
        raise RuntimeError('Restricted opening mediation acceptance failed') from None
    receipt=call(ACTOR,path+'/open-synthetic-incident',201,body)
    require(receipt['status']=='OPEN_SYNTHETIC' and receipt['observation_id']==obs and receipt['opened_by']==ACTOR
        and receipt['simulated'] is True and all(receipt[k] is False for k in
        ('operational_incident','response_authorized','physical_activation_authorized')),'Unexpected incident receipt')
    require(call(ACTOR,path+'/open-synthetic-incident',200,body)==receipt,'Incident replay mismatch')
    call(ACTOR,path+'/open-synthetic-incident',409,{**body,'reason':'Changed'})
    with engine.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM wildfire_synthetic_incidents')==1,'Duplicate incident record')
        require(scalar(c,"SELECT count(*) FROM wildfire_synthetic_incidents i JOIN wildfire_observations o ON i.observation_id=o.id AND i.source_digest=o.payload_sha256 JOIN wildfire_review_decisions d ON i.observation_id=d.observation_id AND i.source_digest=d.source_digest WHERE i.opened_by<>o.submitted_by AND i.opened_by<>d.reviewed_by AND o.submitted_by<>d.reviewed_by")==1,'Source binding mismatch')
        for statement in ('UPDATE wildfire_synthetic_incidents SET reason=reason','DELETE FROM wildfire_synthetic_incidents','TRUNCATE wildfire_synthetic_incidents,wildfire_synthetic_responses,wildfire_synthetic_executions,wildfire_synthetic_closures,wildfire_synthetic_recovery'):
            expect_sqlstate(c,statement,'23514')
        c.execute(text('UPDATE forest_incident_grants SET active=false WHERE organization_id=:org AND unit_id=:unit AND user_id=:actor'),p)
    try:
        call(ACTOR,path+'/open-synthetic-incident',404,body)
    finally:
        with engine.begin() as c:
            identity(c)
            c.execute(text('UPDATE forest_incident_grants SET active=true WHERE organization_id=:org AND unit_id=:unit AND user_id=:actor'),p)
    require(call(ACTOR,path+'/open-synthetic-incident',200,body)==receipt,'Restored grant changed incident')
    print(json.dumps(dict(synthetic_incident_http_checks=checks,immutable_sql_denials=3,
        committed_incidents=1,three_distinct_actors=True,production_authorized=False),sort_keys=True))
    # Reuse the same committed incident. Explicit response authority is distinct
    # from the incident opening grant. All changes belong to this disposable lab.
    with engine.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM wildfire_synthetic_responses')==0,'Response fixture not empty')
        c.execute(text("INSERT INTO forest_response_grants VALUES (:org,:unit,'reviewer',true)"),p)
    checks=0
    path=WILD+'/incidents/'+obs+'/assign-synthetic-response'
    body=dict(source_digest=digest,assigned_to='field',assignment_kind='SYNTHETIC_FIELD_CHECK',reason='Synthetic field exercise only')
    call(ACTOR,path,404,body)
    call('field',path,403,body)
    call('reviewer',path,404,{**body,'assigned_to':'it'})
    call('reviewer',path,404,{**body,'assigned_to':'reviewer'})
    call('reviewer',path,404,{**body,'assigned_to':'absent-field'})
    call('reviewer',path,409,{**body,'source_digest':'0'*64})
    try:
        print(json.dumps(probe_lifecycle_write(engine,obs,stage='assignment'),sort_keys=True))
    except Exception:
        raise RuntimeError('Restricted assignment mediation acceptance failed') from None
    result=call('reviewer',path,201,body)
    require(result['status']=='ASSIGNED_SYNTHETIC' and result['observation_id']==obs
        and result['assigned_to']=='field' and result['assigned_by']=='reviewer'
        and result['source_digest']==digest and result['simulated'] is True
        and all(result[k] is False for k in ('operational_incident','response_authorized','physical_activation_authorized')),
        'Unexpected response receipt')
    require(call('reviewer',path,200,body)==result,'Response replay mismatch')
    call('reviewer',path,409,{**body,'reason':'Changed'})
    with engine.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM wildfire_synthetic_responses')==1,'Duplicate response')
        require(scalar(c,"SELECT count(*) FROM wildfire_synthetic_responses r JOIN wildfire_synthetic_incidents i USING (observation_id,organization_id,unit_id,source_digest) WHERE r.assigned_by<>r.assigned_to AND r.simulated")==1,'Response source binding mismatch')
        for statement in ('UPDATE wildfire_synthetic_responses SET reason=reason','DELETE FROM wildfire_synthetic_responses','TRUNCATE wildfire_synthetic_responses,wildfire_synthetic_executions,wildfire_synthetic_closures,wildfire_synthetic_recovery'):
            expect_sqlstate(c,statement,'23514')
        c.execute(text("UPDATE forest_response_grants SET active=false WHERE organization_id=:org AND unit_id=:unit AND user_id='reviewer'"),p)
    try:
        call('reviewer',path,404,body)
    finally:
        with engine.begin() as c:
            identity(c)
            c.execute(text("UPDATE forest_response_grants SET active=true WHERE organization_id=:org AND unit_id=:unit AND user_id='reviewer'"),p)
    with engine.begin() as c:
        identity(c)
        c.execute(text("UPDATE forest_context_grants SET active=false WHERE organization_id=:org AND unit_id=:unit AND user_id='field'"),p)
    try:
        call('reviewer',path,404,body)
    finally:
        with engine.begin() as c:
            identity(c)
            c.execute(text("UPDATE forest_context_grants SET active=true WHERE organization_id=:org AND unit_id=:unit AND user_id='field'"),p)
    require(call('reviewer',path,200,body)==result,'Restored authority changed response')
    print(json.dumps(dict(synthetic_response_http_checks=checks,immutable_response_sql_denials=3,
        committed_responses=1,production_authorized=False),sort_keys=True))


    # Assigned officer declares the simulated exercise outcome; this is not closure.
    checks=0
    path=WILD+'/incidents/'+obs+'/record-synthetic-execution'
    body=dict(source_digest=digest,outcome='EXERCISE_COMPLETED',note='Synthetic field execution only')
    call('reviewer',path,403,body)
    call(ACTOR,path,403,body)
    call('field',path,409,{**body,'source_digest':'0'*64})
    call('field',path,422,{**body,'outcome':'ACTUAL_FIRE_EXTINGUISHED'})
    try:
        print(json.dumps(probe_lifecycle_write(engine,obs,stage='execution'),sort_keys=True))
    except Exception:
        raise RuntimeError('Restricted execution mediation acceptance failed') from None
    execution=call('field',path,201,body)
    require(execution['status']=='EXECUTION_DECLARED_SYNTHETIC'
        and execution['observation_id']==obs and execution['executed_by']=='field'
        and execution['source_digest']==digest and len(execution['execution_digest'])==64
        and execution['simulated'] is True
        and all(execution[k] is False for k in ('independently_verified','closure_authorized',
              'operational_incident','response_authorized','physical_activation_authorized')),
        'Unexpected execution declaration')
    require(call('field',path,200,body)==execution,'Execution replay mismatch')
    call('field',path,409,{**body,'note':'Changed'})
    call('field',path,409,{**body,'outcome':'EXERCISE_UNABLE_TO_COMPLETE'})
    with engine.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM wildfire_synthetic_executions')==1,'Duplicate execution')
        require(scalar(c,"SELECT count(*) FROM wildfire_synthetic_executions e JOIN wildfire_synthetic_responses r USING (observation_id,organization_id,unit_id,source_digest) WHERE e.executed_by=r.assigned_to AND e.simulated")==1,'Execution source binding mismatch')
        for statement in ('UPDATE wildfire_synthetic_executions SET note=note',
                          'DELETE FROM wildfire_synthetic_executions','TRUNCATE wildfire_synthetic_executions,wildfire_synthetic_closures,wildfire_synthetic_recovery'):
            expect_sqlstate(c,statement,'23514')
        c.execute(text("UPDATE forest_context_grants SET active=false WHERE organization_id=:org AND unit_id=:unit AND user_id='field'"),p)
    try:
        call('field',path,404,body)
    finally:
        with engine.begin() as c:
            identity(c)
            c.execute(text("UPDATE forest_context_grants SET active=true WHERE organization_id=:org AND unit_id=:unit AND user_id='field'"),p)
    require(call('field',path,200,body)==execution,'Restored authority changed execution')
    print(json.dumps(dict(synthetic_execution_http_checks=checks,immutable_execution_sql_denials=3,
        committed_executions=1,production_authorized=False),sort_keys=True))


    # A separate supervisor closes only the completed synthetic exercise.
    closer='incident-closer'
    with engine.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM wildfire_synthetic_closures')==0,'Closure fixture not empty')
        q={**p,'actor':closer}
        c.execute(text("INSERT INTO users(id,organization_id,name,role,active,created_at) VALUES (:actor,:org,:actor,'FOREST_SUPERVISOR',true,:now)"),q)
        c.execute(text('INSERT INTO forest_context_grants VALUES (:org,:unit,:actor,true)'),q)
        for user in (closer,ACTOR,'reviewer'):
            c.execute(text('INSERT INTO forest_closure_grants VALUES (:org,:unit,:actor,true)'),{**p,'actor':user})
    try:
        print(json.dumps(probe_lifecycle_write(engine,obs,stage='closure'),sort_keys=True))
    except Exception:
        raise RuntimeError('Restricted closure mediation acceptance failed') from None
    tokens[closer]=issue_token(Principal(closer,ORG,Role.FOREST_SUPERVISOR),expires_minutes=5)
    checks=0
    path=WILD+'/incidents/'+obs+'/close-synthetic-incident'
    body=dict(execution_digest=execution['execution_digest'],reason='Independent synthetic closure only')
    call('field',path,403,body)
    call(ACTOR,path,404,body)
    call('reviewer',path,404,body)
    call(closer,path,409,{**body,'execution_digest':'0'*64})
    call(closer,path,422,{**body,'actual_fire_extinguished':True})
    closure=call(closer,path,201,body)
    require(closure['status']=='CLOSED_SYNTHETIC' and closure['closed_by']==closer
        and closure['observation_id']==obs and closure['source_digest']==digest
        and closure['execution_digest']==execution['execution_digest']
        and closure['execution_digest_verified'] is True and closure['simulated'] is True
        and all(closure[k] is False for k in ('operational_incident','response_authorized',
            'physical_activation_authorized','actual_fire_extinguished','recovery_verified')),
        'Unexpected closure receipt')
    require(call(closer,path,200,body)==closure,'Closure replay mismatch')
    call(closer,path,409,{**body,'reason':'Changed'})
    with engine.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM wildfire_synthetic_closures')==1,'Duplicate closure')
        require(scalar(c,"SELECT count(*) FROM wildfire_synthetic_closures cl JOIN wildfire_synthetic_executions e USING (observation_id,organization_id,unit_id,source_digest,execution_digest,executed_by,outcome) WHERE cl.closed_by<>cl.executed_by AND cl.closed_by<>cl.assigned_by AND cl.closed_by<>cl.opened_by AND cl.simulated AND e.outcome='EXERCISE_COMPLETED'")==1,'Closure source binding mismatch')
        for statement in ('UPDATE wildfire_synthetic_closures SET reason=reason',
                          'DELETE FROM wildfire_synthetic_closures','TRUNCATE wildfire_synthetic_closures,wildfire_synthetic_recovery'):
            expect_sqlstate(c,statement,'23514')
        c.execute(text('UPDATE forest_closure_grants SET active=false WHERE organization_id=:org AND unit_id=:unit AND user_id=:actor'),q)
    try:
        call(closer,path,404,body)
    finally:
        with engine.begin() as c:
            identity(c)
            c.execute(text('UPDATE forest_closure_grants SET active=true WHERE organization_id=:org AND unit_id=:unit AND user_id=:actor'),q)
    require(call(closer,path,200,body)==closure,'Restored authority changed closure')
    print(json.dumps(dict(synthetic_closure_http_checks=checks,immutable_closure_sql_denials=3,
        committed_closures=1,production_authorized=False),sort_keys=True))


    # Recovery is a specialist planning declaration, not proof of ecological recovery.
    scientist='recovery-science'
    second='recovery-science-2'
    with engine.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM wildfire_synthetic_recovery')==0,'Recovery fixture not empty')
        for user in (scientist,second):
            c.execute(text("INSERT INTO users(id,organization_id,name,role,active,created_at) VALUES (:actor,:org,:actor,'FOREST_SCIENCE',true,:now)"),{**p,'actor':user})
            c.execute(text('INSERT INTO forest_context_grants VALUES (:org,:unit,:actor,true)'),{**p,'actor':user})
        for user in (scientist,closer):
            c.execute(text('INSERT INTO forest_recovery_grants VALUES (:org,:unit,:actor,true)'),{**p,'actor':user})
    try:
        print(json.dumps(probe_lifecycle_write(engine,obs,stage='recovery'),sort_keys=True))
    except Exception:
        raise RuntimeError('Restricted recovery mediation acceptance failed') from None
    for user in (scientist,second):
        tokens[user]=issue_token(Principal(user,ORG,Role.FOREST_SCIENCE),expires_minutes=5)
    checks=0
    path=WILD+'/incidents/'+obs+'/assess-synthetic-recovery'
    body=dict(execution_digest=execution['execution_digest'],assessment_kind='BASELINE_REQUIRED',
              note='Synthetic ecological baseline planning only')
    call('field',path,403,body)
    call(closer,path,403,body)
    call(second,path,404,body)
    call(scientist,path,409,{**body,'execution_digest':'0'*64})
    call(scientist,path,422,{**body,'assessment_kind':'RECOVERED'})
    call(scientist,path,422,{**body,'ecological_outcome_verified':True})
    assessment=call(scientist,path,201,body)
    require(assessment['status']=='RECOVERY_ASSESSMENT_DECLARED_SYNTHETIC'
        and assessment['observation_id']==obs and assessment['assessed_by']==scientist
        and assessment['closed_by']==closer and assessment['source_digest']==digest
        and assessment['execution_digest']==execution['execution_digest']
        and len(assessment['assessment_digest'])==64 and assessment['simulated'] is True
        and all(assessment[k] is False for k in ('recovery_verified','ecological_outcome_verified',
            'actual_fire_extinguished','operational_incident','response_authorized','physical_activation_authorized')),
        'Unexpected recovery assessment receipt')
    require(call(scientist,path,200,body)==assessment,'Assessment replay mismatch')
    call(scientist,path,409,{**body,'note':'Changed'})
    q={**p,'actor':scientist}
    with engine.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM wildfire_synthetic_recovery')==1,'Duplicate recovery assessment')
        require(scalar(c,"SELECT count(*) FROM wildfire_synthetic_recovery a JOIN wildfire_synthetic_closures cl USING (observation_id,organization_id,unit_id,source_digest,execution_digest,closed_by) WHERE a.assessed_by<>a.closed_by AND a.simulated")==1,'Recovery source binding mismatch')
        for statement in ('UPDATE wildfire_synthetic_recovery SET note=note',
                          'DELETE FROM wildfire_synthetic_recovery','TRUNCATE wildfire_synthetic_recovery'):
            expect_sqlstate(c,statement,'23514')
        c.execute(text('UPDATE forest_recovery_grants SET active=false WHERE organization_id=:org AND unit_id=:unit AND user_id=:actor'),q)
    try:
        call(scientist,path,404,body)
    finally:
        with engine.begin() as c:
            identity(c)
            c.execute(text('UPDATE forest_recovery_grants SET active=true WHERE organization_id=:org AND unit_id=:unit AND user_id=:actor'),q)
    require(call(scientist,path,200,body)==assessment,'Restored authority changed recovery assessment')
    print(json.dumps(dict(synthetic_recovery_http_checks=checks,immutable_recovery_sql_denials=3,
        committed_recovery_assessments=1,production_authorized=False),sort_keys=True))

if __name__=='__main__':main()
