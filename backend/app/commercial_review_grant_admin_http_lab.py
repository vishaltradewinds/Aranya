"""Unmounted authenticated cross-organization grant administration proof.

Restricted service forwards verified Ed25519 claims, never caller actor IDs.
Only one canonical synthetic task. No production issuer or grant bootstrap.
"""
import time
from uuid import uuid4
from typing import Literal
from secrets import token_hex
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import APIRouter,Depends,HTTPException,FastAPI
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import create_engine,text
from sqlalchemy.pool import NullPool
from sqlalchemy.exc import DBAPIError,SQLAlchemyError
from .commercial_identity_token import verify,verification_keys,ISSUER,AUDIENCE
from .department_token import KEY_ID
from .commercial_review_grant_canonical_execution_lab import AUTH,REQ,APP,REC,VER,FN,NEW
from .commercial_review_grant_native_lab import DATABASE,SCHEMA,OWNER,ORG,A,BORG,B,R,T,J,REF,HASH
from .db_security_probe import require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role

ROLE="aranya_grant_admin_http"
CREATE=SCHEMA+".create_grant_request"
APPROVE=SCHEMA+".approve_grant_request"
ACTOR=SCHEMA+".assert_grant_actor"
bearer=HTTPBearer(auto_error=False)

class RequestBody(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    task_id:str=Field(min_length=1,max_length=40)
    reviewer_id:str=Field(min_length=1,max_length=40)
    action:Literal["ISSUE","REVOKE"]
    authority_ref:str=Field(min_length=1,max_length=500)

class ApprovalBody(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    request_digest:str=Field(pattern="^[0-9a-f]{64}$")

def install(c,password):
    require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,"aranya_lab","aranya_lab"),"Wrong fixture")
    c.exec_driver_sql(f"CREATE ROLE {ROLE} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
    c.exec_driver_sql(f"GRANT CONNECT ON DATABASE {DATABASE} TO {ROLE}")
    c.exec_driver_sql(f"GRANT USAGE ON SCHEMA {SCHEMA} TO {ROLE}")
    c.execute(text("INSERT INTO public.commercial_identity_epochs VALUES (:id,2)"),{"id":B})
    c.exec_driver_sql(f"GRANT SELECT,UPDATE(epoch) ON public.commercial_identity_epochs TO {OWNER}")
    c.exec_driver_sql(f"GRANT INSERT ON {REQ},{APP} TO {OWNER}")
    c.exec_driver_sql(f"""CREATE FUNCTION {ACTOR}(p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_action text,p_ref text)
       RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog AS $actor$
       BEGIN
         IF session_user<>'{ROLE}' OR p_exp<=extract(epoch FROM clock_timestamp()) OR p_action NOT IN ('ISSUE','REVOKE')
           OR p_ref<>'{REF}' OR NOT ((p_actor='{A}' AND p_org='{ORG}') OR (p_actor='{B}' AND p_org='{BORG}'))
           THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         PERFORM u.id FROM public.users u JOIN public.organizations o ON o.id=u.organization_id
           JOIN public.commercial_identity_epochs e ON e.user_id=u.id
           JOIN {AUTH} g ON g.actor_id=u.id AND g.organization_id=o.id
           WHERE u.id=p_actor AND o.id=p_org AND u.active AND u.role='ADMIN' AND o.org_type='COMMERCIAL'
             AND e.epoch=p_epoch AND g.active AND g.task_id='{NEW}' AND g.action=p_action AND g.authority_ref=p_ref
             AND g.valid_from<=clock_timestamp() AND g.valid_until>clock_timestamp() FOR SHARE OF u,o,e,g;
         IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
       END $actor$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {CREATE}(p_id text,p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_task text,p_reviewer text,p_action text,p_ref text)
       RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $create$
       DECLARE g record; v record; d text; expiry bigint; snapshot jsonb;
       BEGIN
         IF p_actor<>'{A}' OR p_org<>'{ORG}' OR p_task<>'{NEW}' OR p_reviewer<>'{R}'
           OR p_id !~ '^[0-9a-f]{{32}}$' THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         PERFORM {ACTOR}(p_actor,p_org,p_epoch,p_exp,p_action,p_ref);
         PERFORM t.id FROM public.work_tasks t JOIN public.journeys j ON j.id=t.journey_id
           JOIN public.commercial_journey_scope s ON s.journey_id=j.id
           WHERE t.id=p_task AND s.owner_id='{T}' AND j.stakeholder_id=s.owner_id AND s.organization_id=p_org FOR UPDATE OF t;
         IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         SELECT * INTO g FROM public.commercial_task_review_grants WHERE task_id=p_task AND reviewer_id=p_reviewer FOR SHARE;
         IF NOT FOUND OR g.reviewer_org_id<>'{BORG}' OR g.active=(p_action='ISSUE') THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         SELECT * INTO v FROM {VER} WHERE task_id=p_task AND reviewer_id=p_reviewer FOR SHARE;
         IF NOT FOUND OR v.version>=2147483647 THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         snapshot:=jsonb_build_object('schema','aranya.review-grant.snapshot.v1','task_id',p_task,'reviewer_id',p_reviewer,
            'reviewer_org','{BORG}','active',g.active,'authority_ref',g.authority_ref,'version',v.version,'exists',true);
         IF {HASH}(snapshot)<>v.grant_digest OR p_exp<=extract(epoch FROM clock_timestamp()) THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         expiry:=floor(extract(epoch FROM clock_timestamp()))::bigint+300;
         d:={HASH}(jsonb_build_object('schema','aranya.review-grant.lifecycle.v1','request_id',p_id,'task_id',p_task,
           'task_org',p_org,'reviewer_id',p_reviewer,'reviewer_org','{BORG}','initiator_id',p_actor,'action',p_action,
           'expected_version',v.version,'expected_grant_digest',v.grant_digest,'authority_ref',p_ref,'expires_at',expiry));
         INSERT INTO {REQ}(id,task_id,task_org,reviewer_id,reviewer_org,initiator_id,action,expected_version,expected_grant_digest,authority_ref,created_at,expires_at,request_digest)
           VALUES(p_id,p_task,p_org,p_reviewer,'{BORG}',p_actor,p_action,v.version,v.grant_digest,p_ref,clock_timestamp(),to_timestamp(expiry),d);
         RETURN d;
       END $create$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {APPROVE}(p_id text,p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_digest text)
       RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $approve$
       DECLARE q record;
       BEGIN
         IF p_actor<>'{B}' OR p_org<>'{BORG}' THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         PERFORM pg_advisory_xact_lock(hashtextextended(p_id,9));
         SELECT * INTO q FROM {REQ} WHERE id=p_id AND task_id='{NEW}' AND reviewer_id='{R}' AND reviewer_org=p_org;
         IF NOT FOUND OR q.initiator_id<>'{A}' OR q.request_digest<>p_digest OR q.expires_at<=clock_timestamp()
           OR EXISTS(SELECT 1 FROM {APP} WHERE request_id=p_id) THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         PERFORM {ACTOR}(p_actor,p_org,p_epoch,p_exp,q.action,q.authority_ref);
         IF NOT EXISTS(SELECT 1 FROM {VER} WHERE task_id=q.task_id AND reviewer_id=q.reviewer_id
           AND version=q.expected_version AND grant_digest=q.expected_grant_digest)
           THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         INSERT INTO {APP}(request_id,request_digest,reviewer_org,initiator_id,reviewer_id,approver_id,approved_at)
           VALUES(p_id,p_digest,p_org,q.initiator_id,q.reviewer_id,p_actor,clock_timestamp());
         RETURN true;
       END $approve$""")
    for fn,sig in ((ACTOR,"text,text,bigint,bigint,text,text"),(CREATE,"text,text,text,bigint,bigint,text,text,text,text"),(APPROVE,"text,text,text,bigint,bigint,text")):
        c.exec_driver_sql(f"ALTER FUNCTION {fn}({sig}) OWNER TO {OWNER}")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}({sig}) FROM PUBLIC")
        if fn!=ACTOR:c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {fn}({sig}) TO {ROLE}")

def make_router(engine,trust):
    from .db import RUNTIME
    if not(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test" and engine.dialect.name=="postgresql"
           and engine.url.database==DATABASE and engine.url.username==ROLE):raise RuntimeError("Disposable grant administration only")
    router=APIRouter(prefix="/api/v1/reviewer-grants")
    def claims(credentials:HTTPAuthorizationCredentials=Depends(bearer)):
        if credentials is None:raise HTTPException(401,"Authentication required")
        try:t=verify(credentials.credentials,trust)
        except (ValueError,TypeError,OverflowError,jwt.InvalidTokenError):raise HTTPException(401,"Invalid identity") from None
        if t["role"]!="ADMIN":raise HTTPException(403,"Authority denied")
        return t
    def run(sql,t,params):
        try:
            with engine.begin() as c:
                if tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())!=(DATABASE,ROLE,ROLE):
                    raise HTTPException(503,"Administration unavailable")
                return c.execute(text(sql),{**params,"actor":t["sub"],"org":t["org"],"epoch":t["epoch"],"exp":t["exp"]}).scalar_one()
        except DBAPIError as exc:
            if getattr(exc.orig,"sqlstate",None)=="42501":raise HTTPException(403,"Authority denied") from None
            print("Grant administration SQLSTATE="+str(getattr(exc.orig,"sqlstate",None)),flush=True)
            raise HTTPException(503,"Administration unavailable") from None
        except SQLAlchemyError:raise HTTPException(503,"Administration unavailable") from None
    @router.post("/requests",status_code=201)
    def create(body:RequestBody,t=Depends(claims)):
        rid=uuid4().hex
        d=run(f"SELECT {CREATE}(:id,:actor,:org,:epoch,:exp,:task,:reviewer,:action,:ref)",t,
              {"id":rid,"task":body.task_id,"reviewer":body.reviewer_id,"action":body.action,"ref":body.authority_ref})
        return {"id":rid,"request_digest":d,"state":"PENDING","production_authorized":False}
    @router.post("/requests/{rid}/approval",status_code=201)
    def approve(rid:str,body:ApprovalBody,t=Depends(claims)):
        if len(rid)!=32 or any(x not in "0123456789abcdef" for x in rid):raise HTTPException(403,"Authority denied")
        run(f"SELECT {APPROVE}(:id,:actor,:org,:epoch,:exp,:digest)",t,{"id":rid,"digest":body.request_digest})
        return {"id":rid,"state":"APPROVED","production_authorized":False}
    return router

def qualify(admin,executor):
    from fastapi.testclient import TestClient
    pw=token_hex(32)
    with admin.begin() as c:install(c,pw)
    service=create_engine(admin.url.set(username=ROLE,password=pw),poolclass=NullPool,hide_parameters=True)
    checks=0
    try:
        with service.begin() as c:
            check_runtime_role(c)
            for sql in (f"SELECT * FROM {REQ}",f"INSERT INTO {APP} SELECT * FROM {APP} WHERE false",f"SELECT {FN}('canonical-issue')",
                        "UPDATE public.commercial_task_review_grants SET active=true WHERE false"):
                expect_sqlstate(c,sql,"42501");checks+=1
        key=Ed25519PrivateKey.generate()
        trust=verification_keys(key.public_key().public_bytes_raw().hex())
        def header(actor,org,epoch=2,role="ADMIN"):
            now=int(time.time())
            return {"Authorization":"Bearer "+jwt.encode(dict(sub=actor,org=org,role=role,epoch=epoch,iat=now,exp=now+300,iss=ISSUER,aud=AUDIENCE),key,algorithm="EdDSA",headers={"kid":KEY_ID})}
        ha,hb=header(A,ORG),header(B,BORG)
        app=FastAPI();app.include_router(make_router(service,trust))
        url="/api/v1/reviewer-grants/requests"
        body=dict(task_id=NEW,reviewer_id=R,action="ISSUE",authority_ref=REF)
        with TestClient(app) as client:
            def post(path,payload,expected,headers=None):
                nonlocal checks
                resp=client.post(path,json=payload,headers=headers or {})
                require(resp.status_code==expected,"Grant administration HTTP mismatch: "+str(resp.status_code));checks+=1
                return resp.json()
            post(url,body,401)
            post(url,body,403,header(A,ORG,1))
            post(url,body,403,hb)
            post(url,{**body,"task_id":"foreign-task"},403,ha)
            post(url,{**body,"actor_id":B},422,ha)
            response=post(url,body,201,ha)
            rid=response["id"];approval={"request_digest":response["request_digest"]};path=url+"/"+rid+"/approval"
            with executor.begin() as c:expect_sqlstate(c,f"SELECT {FN}('{rid}')","42501");checks+=1
            post(path,approval,403,ha)
            post(path,{"request_digest":"0"*64},403,hb)
            post(path,approval,403,header(B,BORG,1))
            post(path,approval,201,hb)
            post(path,approval,403,hb)
        with executor.begin() as c:require(scalar(c,f"SELECT {FN}(:id)",{"id":rid})==7,"Approved execution failed");checks+=1
        with admin.connect() as c:
            require(scalar(c,f"SELECT version FROM {VER} WHERE task_id=:t AND reviewer_id=:r",{"t":NEW,"r":R})==7,"Version not committed");checks+=1
            require(scalar(c,f"SELECT count(*) FROM {REC} WHERE request_id=:id",{"id":rid})==1,"Receipt missing");checks+=1
        return checks
    finally:
        service.dispose()
        with admin.begin() as c:
            c.exec_driver_sql(f"DROP OWNED BY {ROLE}")
            c.exec_driver_sql(f"DROP ROLE {ROLE}")
