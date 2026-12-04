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
        for statement in ('UPDATE wildfire_synthetic_incidents SET reason=reason','DELETE FROM wildfire_synthetic_incidents','TRUNCATE wildfire_synthetic_incidents,wildfire_synthetic_responses'):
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

if __name__=='__main__':main()
