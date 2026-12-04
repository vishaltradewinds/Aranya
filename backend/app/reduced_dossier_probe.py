"""Synthetic-only reduced runtime actor-bound dossier HTTP qualification."""
import json
import os
import sys
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from .auth import Principal,Role,issue_token
from .department_dossier import make_department_dossier_app
from .restricted_runtime_probe import ACTOR_LOGINS,ORG,UNIT,DECOY,FIELD,REVIEWER

def serve():
    url=make_url(os.environ['ARANYA_REDUCED_DOSSIER_URL'])
    if (os.getuid()!=10001 or url.drivername!='postgresql+psycopg' or
        url.host!='db' or url.database!='aranya_lab' or url.username not in ACTOR_LOGINS
        or not url.password or url.query or os.environ.get('ARANYA_REDUCED_DOSSIER_FIXTURE')!='true'):
        raise RuntimeError('Synthetic actor-bound dossier fixture required')
    actor,role=ACTOR_LOGINS[url.username]
    if not os.environ.get('ARANYA_SYNTHETIC_DOSSIER_VERIFY_KEY') or 'ARANYA_JWT_SECRET' in os.environ:
        raise RuntimeError('Verification-only dossier runtime required')
    try:
        issue_token(Principal(actor,ORG,Role(role)))
    except RuntimeError:
        pass
    else:
        raise RuntimeError('Verifier can issue tokens')
    import uvicorn
    db=create_engine(url,hide_parameters=True,pool_size=1,max_overflow=0,pool_pre_ping=True)
    uvicorn.run(make_department_dossier_app(db,actor=Principal(actor,ORG,Role(role)),
        login=url.username,simulation=True),host='0.0.0.0',port=8000,access_log=False)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def checks():
    from .hierarchy_bom import EQUIPMENT_FUNCTIONS
    from time import sleep
    opener=build_opener(ProxyHandler({}),NoRedirect())
    hosts={'field':'http://aranya-reduced-field:8000','reviewer':'http://aranya-reduced-reviewer:8000'}
    bundle=json.load(sys.stdin)
    tokens=bundle['tokens']
    invalid={'wrong_signature','wrong_issuer','wrong_audience','expired','excess_lifetime','wrong_kid','hs256'}
    if set(tokens)!={'field','reviewer','forged'}|invalid:
        raise RuntimeError('Incomplete dossier issuer fixture')
    base='/api/v1/forest/units/'+UNIT
    other='/api/v1/forest/units/'+DECOY
    count=0
    def call(server,method,path,who,status,body=None):
        nonlocal count
        headers={'Authorization':'Bearer '+tokens[who]} if who else {}
        headers['Content-Type']='application/json'
        req=Request(hosts[server]+path,data=None if body is None else json.dumps(body).encode(),
            headers=headers,method=method)
        try:
            with opener.open(req,timeout=5) as r: code,data=r.status,json.loads(r.read(524288))
        except HTTPError as e: code,data=e.code,json.loads(e.read(524288))
        if code!=status: raise RuntimeError('Unexpected reduced dossier HTTP status '+method+' '+path)
        count+=1
        return data
    for actor in ('field','reviewer'):
        for i in range(30):
            try:
                call(actor,'GET',base+'/context',actor,200)
                break
            except OSError:
                if i==29: raise RuntimeError('Actor service not ready') from None
                sleep(1)
        opposite='reviewer' if actor=='field' else 'field'
        call(actor,'GET',base+'/context',opposite,404)
        call(actor,'GET',base+'/context',None,401)
        for invalid_token in sorted(invalid):
            call(actor,'GET',base+'/context',invalid_token,401)
        call(actor,'GET',other+'/context',actor,404)
        for path in ('/docs','/openapi.json','/api/v1/lots',base+('/dossier-review' if actor=='field' else '/dossiers')):
            call(actor,'GET',path,actor,404)
            call(actor,'POST',path,actor,404,{})
    equipment=[dict(function=k,quantity=0,existing_quantity=0) for k in EQUIPMENT_FUNCTIONS]
    equipment[0]=dict(function='EQ01',quantity=2,existing_quantity=1,watts_per_unit=10.0,
        hours_per_day=12.0,unit_cost_inr=1000.0,annual_maintenance_inr_per_unit=100.0)
    inputs=dict(site_reference='VIRTUAL-REDUCED',input_basis='SYNTHETIC_SCENARIO',equipment=equipment,
        conversion_efficiency=0.8,autonomy_days=2.0,battery_usable_fraction=0.5,
        battery_derating_fraction=0.8,battery_nominal_voltage_v=12.0)
    plan=call('field','POST',base+'/site-design','field',200,inputs)
    assert plan['battery_rated_ah']==125 and not plan['persisted'] and not plan['physical_activation_authorized']
    body=dict(request_key='reduced-actor-http-proof',virtual_site='VIRTUAL-REDUCED',
        purpose='Synthetic reduced runtime proof',virtual_sets=1,engineering_input=inputs,
        engineering_input_sha256=plan['input_sha256'])
    call('field','POST',base+'/dossiers','field',409,{**body,'engineering_input_sha256':'0'*64})
    call('field','POST',base+'/dossiers','forged',404,body)
    call('field','POST',other+'/dossiers','field',404,body)
    draft=call('field','POST',base+'/dossiers','field',201,body)
    assert call('field','POST',base+'/dossiers','field',200,body)['id']==draft['id']
    suffix='/'+draft['id']
    exported=call('field','GET',base+'/dossiers'+suffix+'/engineering-export','field',200)
    assert exported['dossier_sha256']==draft['digest'] and exported['procurement_authorized_inr']==0
    call('reviewer','GET',base+'/dossier-review'+suffix+'/engineering-export','reviewer',404)
    assert call('field','POST',base+'/dossiers'+suffix+'/request-review','field',200,
        {'digest':draft['digest']})['review_requested']
    assert call('reviewer','GET',base+'/dossier-review'+suffix+'/engineering-export','reviewer',200)==exported
    assert any(x['id']==draft['id'] for x in call('reviewer','GET',base+'/dossier-review','reviewer',200)['items'])
    review=dict(digest=draft['digest'],decision='RETURN_FOR_CORRECTION',reason='Synthetic reduced HTTP proof')
    call('reviewer','POST',other+'/dossier-review'+suffix,'reviewer',404,review)
    result=call('reviewer','POST',base+'/dossier-review'+suffix,'reviewer',201,review)
    assert result['reviewed_by']==REVIEWER and not result['physical_activation_authorized']
    assert call('reviewer','POST',base+'/dossier-review'+suffix,'reviewer',200,review)['reviewed_by']==REVIEWER
    assert not any(x['id']==draft['id'] for x in call('reviewer','GET',base+'/dossier-review','reviewer',200)['items'])
    print(json.dumps(dict(reduced_dossier_http_checks=count,verification_only_negative_checks=14,synthetic=True,production_authorized=False)))

if __name__=='__main__':
    if sys.argv[1:]==['serve']: serve()
    elif sys.argv[1:]==['check']: checks()
    else: raise SystemExit('Qualification mode required')
