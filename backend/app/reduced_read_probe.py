"""Qualification-only native HTTP checks for the reduced read runtime.

The owner-side fixture creates temporary RLS logins. The reduced HTTP server
receives only its scoped URL, never the lab owner credentials.
"""
import json
import os
import sys
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from .auth import Principal, Role, issue_token
from .db_login_probe import ROLES,TENANTS,USERS,UNIT,OTHER_UNIT
from .department_read import make_department_read_app

def server():
    url=make_url(os.environ['ARANYA_REDUCED_READ_URL'])
    if (os.getuid()!=10001 or url.drivername!='postgresql+psycopg' or
        url.host!='db' or url.database!='aranya_lab' or url.username not in ROLES
        or not url.password or url.query or os.environ.get('ARANYA_REDUCED_READ_FIXTURE')!='true'):
        raise RuntimeError('Restricted synthetic read fixture required')
    if os.environ.get('ARANYA_SYNTHETIC_READ_VERIFY_KEY'):
        if 'ARANYA_JWT_SECRET' in os.environ:
            raise RuntimeError('Verifier contains symmetric signing material')
        try:
            issue_token(Principal(USERS[0],TENANTS[0],Role.FOREST_FIELD))
        except RuntimeError:
            pass
        else:
            raise RuntimeError('Verifier can issue tokens')
    import uvicorn
    engine=create_engine(url,pool_pre_ping=True,hide_parameters=True)
    uvicorn.run(make_department_read_app(engine,simulation=True),host='0.0.0.0',port=8000,access_log=False)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def checks(index):
    opener=build_opener(ProxyHandler({}),NoRedirect())
    bundle=json.load(sys.stdin)
    tokens=bundle['tokens']
    invalid=bundle['invalid']
    if len(tokens)!=2 or set(invalid)!={'wrong_signature','wrong_issuer','wrong_audience','expired','excess_lifetime','wrong_kid','hs256'}:
        raise RuntimeError('Incomplete issuer fixture')
    def call(path,which,expected,method='GET'):
        headers={'Authorization':'Bearer '+tokens[which]} if which is not None else {}
        req=Request('http://aranya-restricted-reduced:8000'+path,headers=headers,method=method)
        try:
            with opener.open(req,timeout=5) as r: status,body=r.status,json.loads(r.read(524288))
        except HTTPError as e: status,body=e.code,json.loads(e.read(524288))
        if status!=expected: raise RuntimeError('Restricted HTTP status mismatch')
        return body
    base='/api/v1/forest/units/'+UNIT
    decoy='/api/v1/forest/units/'+OTHER_UNIT
    assert call('/health/ready',None,200)=={'status':'ready'}
    assert call(base+'/context',index,200)['id']==UNIT
    assert len(call(base+'/asu-sets',index,200)['items'])==1
    assert len(call(base+'/equipment-workspace',index,200)['items'][0]['devices'])==(3 if index==0 else 0)
    assert sum(x['receipt_count'] for x in call(base+'/device-health',index,200)['items'])==(6 if index==0 else 0)
    call(base+'/context',None,401)
    call(base+'/context',1-index,404)
    call(decoy+'/context',index,404)
    for suffix in ('/asu-sets','/equipment-workspace','/device-health'):
        assert call(base+suffix,1-index,200)['items']==[]
        assert call(decoy+suffix,index,200)['items']==[]
    for path in ('/docs','/openapi.json','/api/v1/lots','/api/v1/ai/understand',base+'/dossiers'):
        call(path,index,404)
        call(path,index,404,'POST')
    for token in invalid.values():
        tokens.append(token)
        call(base+'/context',len(tokens)-1,401)
    print(json.dumps({'verification_only_negative_checks':len(invalid),'restricted_http_checks':24,'synthetic':True,'tenant_index':index,
                      'production_authorized':False}))

if __name__=='__main__':
    if sys.argv[1:]==['serve']: server()
    elif sys.argv[1:] in (['check','0'],['check','1']): checks(int(sys.argv[2]))
    else: raise SystemExit('Qualification mode required')
