"""Disposable native lab acceptance for the synthetic satellite register."""
import base64
import json
from hashlib import sha256
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
from sqlalchemy import text
from .auth import Principal, issue_token
from .lab_demo import ORG, UNIT, SET, USERS, NoRedirect
from .fsi_adapter import HEADER, FORMAT, GRID
from .db_security_probe import identity, require, scalar, expect_sqlstate


def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test' and engine.dialect.name=='postgresql','Disposable lab required')
    check_database(engine,managed=True)
    with engine.begin() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM forest_satellite_fixtures')==0,'Satellite register not empty')
        c.execute(text("INSERT INTO forest_fsi_grants VALUES (:org,:unit,:set,'reviewer',true,true)"),dict(org=ORG,unit=UNIT,set=SET))
    tokens={u:issue_token(Principal(u,ORG,role),expires_minutes=5) for u,role in USERS.items()}
    opener=build_opener(ProxyHandler({}),NoRedirect())
    path=f'/api/v1/forest/units/{UNIT}/asu-sets/{SET}/spatial-assessment'
    def call(user,suffix,expected,body=None):
        req=Request('http://127.0.0.1:8000'+path+suffix,data=None if body is None else json.dumps(body).encode(),
                    headers={'Authorization':'Bearer '+tokens[user],'Content-Type':'application/json'})
        try:
            with opener.open(req,timeout=10) as response:
                status=response.status
                data=json.loads(response.read(1048576))
        except HTTPError as exc:
            status=exc.code;data=None;exc.close()
        require(status==expected,'Unexpected satellite acceptance response')
        return data
    raw=(','.join(HEADER)+'\n'+','.join((FORMAT,GRID,'SYN-native','VIIRS','2026-01-01T00:00:00Z','25','60','true'))+'\n').encode()
    digest=sha256(raw).hexdigest()
    body={'source_base64':base64.b64encode(raw).decode('ascii')}
    call('field','/satellite-fixtures',403,body)
    receipt=call('reviewer','/satellite-fixtures',201,body)
    require(receipt['fixture_sha256']==digest and receipt['official_source_verified'] is False,'Unexpected source receipt')
    require(call('reviewer','/satellite-fixtures',200,body)==receipt,'Replay mismatch')
    query='?run=acceptance&fixture_sha256='+digest+'&radius=0&window_seconds=86400'
    report=call('reviewer',query,200)['satellite_comparison']
    require(len(report['candidates'])==1 and len(report['candidates'][0]['links'])==3,'Evidence correlation mismatch')
    require(report['confidence'] is None and report['official_source_verified'] is False and report['operational_incident'] is False and report['feedback_sent'] is False,'Unexpected authority')
    with engine.begin() as c:
        require(scalar(c,'SELECT count(*) FROM forest_satellite_fixtures')==1,'Duplicate fixture')
        require(bytes(scalar(c,'SELECT source_bytes FROM forest_satellite_fixtures'))==raw,'Source bytes changed')
        expect_sqlstate(c,'UPDATE forest_satellite_fixtures SET alert_count=2','23514')
        expect_sqlstate(c,'DELETE FROM forest_satellite_fixtures','23514')
        expect_sqlstate(c,'TRUNCATE forest_satellite_fixtures','23514')
        c.execute(text("UPDATE forest_fsi_grants SET can_read=false WHERE user_id='reviewer'"))
    try:
        call('reviewer',query,404)
    finally:
        with engine.begin() as c:
            c.execute(text("UPDATE forest_fsi_grants SET can_read=true WHERE user_id='reviewer'"))
    print(json.dumps({'synthetic':True,'stored_fixtures':1,'candidate_alerts':1,'ground_observation_links':3,
                      'blocked_mutations':3,'replay_preserved':True,'read_revocation_verified':True,'official_source_verified':False}))


if __name__=='__main__':main()
