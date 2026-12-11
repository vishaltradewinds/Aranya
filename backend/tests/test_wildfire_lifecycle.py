"""Lifecycle is a scoped read projection, not another state store."""
from sqlalchemy import text
from app.auth import Role
from app.wildfire_lifecycle import make_lifecycle_router
from test_wildfire_review import db as review_db,headers,review
from test_wildfire_incident import db as incident_db,opening
from test_wildfire_response import db as response_db,assign
from test_wildfire_execution import db as execution_db,execute
from test_wildfire_closure import db as closure_db,close
from test_wildfire_recovery import db,client,assess

def setup(db,simulation=True):
    c=client(db)
    c.app.include_router(make_lifecycle_router(db,simulation=simulation))
    return c

def get(c,user='n',role=Role.FOREST_SUPERVISOR,org='a',unit='beat'):
    return c.get(f'/api/v1/wildfire/units/{unit}/incident-lifecycle',headers=headers(user,org,role))

def record(c,user,role,stage,action):
    res=get(c,user,role)
    assert res.status_code==200,res.text
    assert res.headers['Cache-Control']=='no-store'
    data=res.json()
    assert data['simulated'] is True
    assert all(data[k] is False for k in ('operational_incident','response_authorized','physical_activation_authorized','ecological_outcome_verified'))
    assert len(data['items'])==1
    row=data['items'][0]
    assert row['observation_id']=='candidate' and row['stage']==stage and row['next_action']==action
    assert set(row)=={'observation_id','kind','observed_at','stage','next_action','source_digest','execution_digest','assessment_kind'}
    return row

def test_full_lifecycle(db):
    c=setup(db)
    assert get(c).json()['items']==[]
    assert review(c).status_code==201
    record(c,'n',Role.FOREST_SUPERVISOR,'REVIEWED_CANDIDATE','OPEN_INCIDENT')
    assert get(c,'r').json()['items']==[]
    assert opening(c).status_code==201
    record(c,'s',Role.FOREST_CONTROL_ROOM,'INCIDENT_OPENED','ASSIGN_RESPONSE')
    assert assign(c).status_code==201
    record(c,'f',Role.FOREST_FIELD,'RESPONSE_ASSIGNED','RECORD_EXECUTION')
    result=execute(c)
    assert result.status_code==201
    digest=result.json()['execution_digest']
    assert record(c,'r',Role.FOREST_SUPERVISOR,'EXECUTION_DECLARED','CLOSE_INCIDENT')['execution_digest']==digest
    assert close(c,digest).status_code==201
    record(c,'science',Role.FOREST_SCIENCE,'CLOSED','ASSESS_RECOVERY')
    assert assess(c,digest).status_code==201
    record(c,'science',Role.FOREST_SCIENCE,'RECOVERY_ASSESSMENT_DECLARED',None)
    record(c,'f',Role.FOREST_FIELD,'RECOVERY_ASSESSMENT_DECLARED',None)

def test_incomplete_execution_no_close_action(db):
    c=setup(db)
    assert review(c).status_code==201
    assert opening(c).status_code==201
    assert assign(c).status_code==201
    assert execute(c,outcome='EXERCISE_UNABLE_TO_COMPLETE').status_code==201
    assert record(c,'r',Role.FOREST_SUPERVISOR,'EXECUTION_INCOMPLETE',None)['execution_digest'] is None

def test_isolation_and_revocation(db):
    c=setup(db)
    assert review(c).status_code==201
    assert get(c,org='b').status_code==404
    assert get(c,unit='other').status_code==404
    assert get(c,'f',Role.FOREST_FIELD).json()['items']==[]
    assert get(c,'science',Role.FOREST_SCIENCE).json()['items']==[]
    with db.begin() as conn:
        conn.execute(text("UPDATE forest_incident_grants SET active=false WHERE user_id='n'"))
        conn.execute(text("UPDATE forest_closure_grants SET active=false WHERE user_id='n'"))
    assert get(c).status_code==404
    assert c.get('/api/v1/wildfire/units/beat/incident-lifecycle').status_code==401
    assert get(setup(db,False)).status_code==403
