"""Canonical request/approval mediation in the disposable executor fixture.

No public registration, main application mount, or production credential grant.
The service login is trusted to forward verified token claims, not arbitrary HTTP body actor IDs.
"""
from uuid import uuid4
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field
import jwt
from fastapi import APIRouter,Depends,HTTPException,FastAPI
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError,SQLAlchemyError
from .commercial_identity_admin_write_lab import RequestBody,ApprovalBody
from .commercial_identity_token import verify
from .commercial_identity_canonical_probe import DATABASE,HTTP_ROLE,SCHEMA,OWNER,ORG,A,B,T
from .db_security_probe import require,scalar,expect_sqlstate

CREATE=SCHEMA+".create_request"
APPROVE=SCHEMA+".approve_request"
DIGEST=SCHEMA+".lifecycle_digest"
ACTOR=SCHEMA+".assert_actor"
bearer=HTTPBearer(auto_error=False)

class InvitationBody(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    action:Literal["INVITE"]
    target_id:str=Field(pattern="^[a-z0-9-]{1,40}$")
    target_role:Literal["PRODUCER","FPO","AGGREGATOR","PROCESSOR","BUYER","TRANSPORTER","WAREHOUSE","RESEARCH"]
    identity_binding:str=Field(pattern="^[0-9a-f]{64}$")
    authority_ref:str=Field(pattern="^[a-z0-9-]{1,256}$")


def install(c):
    require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,"aranya_lab","aranya_lab"),"Wrong disposable database")
    c.exec_driver_sql(f"GRANT INSERT ON public.commercial_identity_requests,public.commercial_identity_approvals TO {OWNER}")
    c.exec_driver_sql(f"""CREATE FUNCTION {DIGEST}(p_id text,p_org text,p_target text,p_actor text,p_action text,p_epoch bigint,p_expires bigint,p_ref text)
       RETURNS text LANGUAGE sql IMMUTABLE SET search_path=pg_catalog AS $digest_body$
       SELECT encode(sha256(convert_to('{{"action":'||to_json(p_action)::text||',"authority_ref":'||to_json(p_ref)::text||
          ',"expected_version":'||p_epoch::text||',"expires_at":'||p_expires::text||
          ',"initiator_id":'||to_json(p_actor)::text||',"organization_id":'||to_json(p_org)::text||
          ',"request_id":'||to_json(p_id)::text||',"schema":"aranya.identity.lifecycle.v1","target_id":'||to_json(p_target)::text||'}}','UTF8')),'hex')
       $digest_body$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {ACTOR}(p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_action text,p_ref text)
        RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog AS $actor_body$
        BEGIN
          IF session_user<>'{HTTP_ROLE}' OR p_org<>'{ORG}' OR p_exp<=extract(epoch FROM clock_timestamp())
             THEN RAISE EXCEPTION 'Authority denied' USING ERRCODE='42501'; END IF;
          PERFORM u.id FROM public.users u JOIN public.organizations o ON o.id=u.organization_id
             JOIN public.commercial_identity_epochs e ON e.user_id=u.id
             JOIN public.commercial_identity_authorities g ON g.user_id=u.id AND g.organization_id=u.organization_id
             WHERE u.id=p_actor AND u.organization_id=p_org AND u.active AND u.role='ADMIN'
             AND o.org_type<>'FOREST_DEPARTMENT' AND e.epoch=p_epoch AND g.active
             AND g.scope=p_action AND g.authority_ref=p_ref AND g.valid_from<=clock_timestamp()
             AND g.valid_until>clock_timestamp() FOR SHARE OF u,o,e,g;
          IF NOT FOUND THEN RAISE EXCEPTION 'Authority denied' USING ERRCODE='42501'; END IF;
        END $actor_body$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {CREATE}(p_id text,p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_target text,p_action text,p_expected bigint,p_ref text)
        RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $create_body$
        DECLARE expires bigint; d text;
        BEGIN
          IF p_actor=p_target OR p_action NOT IN ('ACTIVATE','REVOKE') OR p_expected NOT BETWEEN 0 AND 2147483646
             OR p_id !~ '^[a-z0-9-]+$' OR p_actor !~ '^[a-z0-9-]+$' OR p_target !~ '^[a-z0-9-]+$'
             OR p_org !~ '^[a-z0-9-]+$' OR p_ref !~ '^[a-z0-9-]+$'
             THEN RAISE EXCEPTION 'Request denied' USING ERRCODE='42501'; END IF;
          PERFORM id FROM public.users WHERE id IN(p_actor,p_target) ORDER BY id FOR UPDATE;
          PERFORM {ACTOR}(p_actor,p_org,p_epoch,p_exp,p_action,p_ref);
          PERFORM u.id FROM public.users u JOIN public.commercial_identity_epochs e ON e.user_id=u.id
             WHERE u.id=p_target AND u.organization_id=p_org AND e.epoch=p_expected
             AND u.active=(p_action='REVOKE') AND u.role IN ('PRODUCER','FPO','AGGREGATOR','PROCESSOR','BUYER','TRANSPORTER','WAREHOUSE','COMPLIANCE','RESEARCH')
             FOR SHARE OF e;
          IF NOT FOUND THEN RAISE EXCEPTION 'Target unavailable' USING ERRCODE='42501'; END IF;
          expires:=floor(extract(epoch FROM clock_timestamp()))::bigint+300;
          d:={DIGEST}(p_id,p_org,p_target,p_actor,p_action,p_expected,expires,p_ref);
          INSERT INTO public.commercial_identity_requests(id,organization_id,initiator_id,target_id,action,expected_epoch,authority_ref,request_digest,created_at,expires_at)
             VALUES(p_id,p_org,p_actor,p_target,p_action,p_expected,p_ref,d,clock_timestamp(),to_timestamp(expires));
          RETURN d;
        END $create_body$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {APPROVE}(p_id text,p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_digest text)
        RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $approve_body$
        DECLARE q record; n integer;
        BEGIN
          PERFORM pg_advisory_xact_lock(hashtextextended(p_id,0));
          SELECT * INTO q FROM public.commercial_identity_requests WHERE id=p_id AND organization_id=p_org AND action IN ('ACTIVATE','REVOKE');
          IF NOT FOUND OR p_actor IN(q.initiator_id,q.target_id) OR q.expires_at<=clock_timestamp()
             OR p_digest<>q.request_digest OR q.request_digest<>{DIGEST}(q.id,q.organization_id,q.target_id,q.initiator_id,q.action,q.expected_epoch,extract(epoch FROM q.expires_at)::bigint,q.authority_ref)
             OR EXISTS(SELECT 1 FROM public.commercial_identity_approvals WHERE request_id=p_id)
             OR EXISTS(SELECT 1 FROM public.commercial_identity_execution_receipts WHERE request_id=p_id)
             THEN RAISE EXCEPTION 'Approval denied' USING ERRCODE='42501'; END IF;
          PERFORM id FROM public.users WHERE id IN(q.initiator_id,p_actor,q.target_id) ORDER BY id FOR UPDATE;
          PERFORM {ACTOR}(p_actor,p_org,p_epoch,p_exp,q.action,q.authority_ref);
          PERFORM g.id FROM public.commercial_identity_authorities g
             JOIN public.users u ON u.id=g.user_id AND u.organization_id=g.organization_id
             WHERE u.id=q.initiator_id AND u.active AND u.role='ADMIN' AND u.organization_id=p_org
             AND g.active AND g.scope=q.action AND g.authority_ref=q.authority_ref
             AND g.valid_from<=clock_timestamp() AND g.valid_until>clock_timestamp() FOR SHARE OF g;
          IF NOT FOUND THEN RAISE EXCEPTION 'Initiator authority denied' USING ERRCODE='42501'; END IF;
          PERFORM u.id FROM public.users u JOIN public.commercial_identity_epochs e ON e.user_id=u.id
             WHERE u.id=q.target_id AND u.organization_id=p_org AND e.epoch=q.expected_epoch
             AND u.active=(q.action='REVOKE') AND u.role IN ('PRODUCER','FPO','AGGREGATOR','PROCESSOR','BUYER','TRANSPORTER','WAREHOUSE','COMPLIANCE','RESEARCH')
             FOR SHARE OF e;
          IF NOT FOUND OR q.expires_at<=clock_timestamp() OR p_exp<=extract(epoch FROM clock_timestamp())
             THEN RAISE EXCEPTION 'Target unavailable' USING ERRCODE='42501'; END IF;
          INSERT INTO public.commercial_identity_approvals VALUES(p_id,p_actor,p_digest,clock_timestamp());
        END $approve_body$""")
    for fn,signature,exposed in (
        (DIGEST,"text,text,text,text,text,bigint,bigint,text",False),
        (ACTOR,"text,text,bigint,bigint,text,text",False),
        (CREATE,"text,text,text,bigint,bigint,text,text,bigint,text",True),
        (APPROVE,"text,text,text,bigint,bigint,text",True)):
        c.exec_driver_sql(f"ALTER FUNCTION {fn}({signature}) OWNER TO {OWNER}")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}({signature}) FROM PUBLIC")
        if exposed:
            c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {fn}({signature}) TO {HTTP_ROLE}")

def make_router(engine,trust,*,enrollment_lab=False):
    from .db import RUNTIME
    if not (RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test" and
            engine.dialect.name=="postgresql" and engine.url.database==DATABASE and engine.url.username==HTTP_ROLE):
        raise RuntimeError("Disposable canonical request fixture required")
    router=APIRouter(prefix="/api/v1/identity")
    def claims(credentials:HTTPAuthorizationCredentials=Depends(bearer)):
        if credentials is None:
            raise HTTPException(401,"Authentication required")
        try:
            token=verify(credentials.credentials,trust)
        except (ValueError,TypeError,OverflowError,jwt.InvalidTokenError):
            raise HTTPException(401,"Invalid identity token") from None
        if token["role"]!="ADMIN":
            raise HTTPException(403,"Authority denied")
        return token
    def run(sql,token,params):
        try:
            with engine.begin() as c:
                if tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())!=(DATABASE,HTTP_ROLE,HTTP_ROLE):
                    raise HTTPException(503,"Administration unavailable")
                return c.execute(text(sql),{**params,"actor":token["sub"],"org":token["org"],"epoch":token["epoch"],"exp":token["exp"]}).scalar_one()
        except DBAPIError as exc:
            if getattr(exc.orig,"sqlstate",None)=="42501":
                raise HTTPException(403,"Administration denied") from None
            # Diagnostic only in this disposable fixture; never print SQL or parameters.
            print("Canonical identity lab database failure SQLSTATE="+str(getattr(exc.orig,"sqlstate",None)),flush=True)
            raise HTTPException(503,"Administration unavailable") from None
        except SQLAlchemyError:
            raise HTTPException(503,"Administration unavailable") from None
    if enrollment_lab:
        from .commercial_identity_dashboard_native_lab import LIST,RECEIPT
        @router.get("/requests")
        def list_requests(token=Depends(claims)):
            return run(f"SELECT {LIST}(:actor,:org,:epoch,:exp)",token,{})
        @router.get("/requests/{request_id}/receipt")
        def read_receipt(request_id:str,token=Depends(claims)):
            if not 1<=len(request_id)<=40:
                raise HTTPException(403,"Administration denied")
            return run(f"SELECT {RECEIPT}(:id,:actor,:org,:epoch,:exp)",token,{"id":request_id})
    @router.post("/requests",status_code=201)
    def create(body:RequestBody|InvitationBody,token=Depends(claims)):
        rid=uuid4().hex
        if isinstance(body,InvitationBody):
            if not enrollment_lab:
                raise HTTPException(403,"Invitation creation not qualified")
            digest=run(f"SELECT {SCHEMA}.create_invitation(:id,:actor,:org,:epoch,:exp,:target,:role,:binding,:ref)",token,
                       {"id":rid,"target":body.target_id,"role":body.target_role,"binding":body.identity_binding,"ref":body.authority_ref})
            return {"id":rid,"request_digest":digest,"state":"PENDING","production_authorized":False}
        digest=run(f"SELECT {CREATE}(:id,:actor,:org,:epoch,:exp,:target,:action,:expected,:ref)",token,
                   {"id":rid,"target":body.target_id,"action":body.action,"expected":body.expected_epoch,"ref":body.authority_ref})
        return {"id":rid,"request_digest":digest,"state":"PENDING","production_authorized":False}
    @router.post("/requests/{request_id}/approval",status_code=201)
    def approve(request_id:str,body:ApprovalBody,token=Depends(claims)):
        if not 1<=len(request_id)<=40:
            raise HTTPException(403,"Administration denied")
        routine=SCHEMA+".approve_governed_request" if enrollment_lab else APPROVE
        run(f"SELECT {routine}(:id,:actor,:org,:epoch,:exp,:digest)",token,{"id":request_id,"digest":body.request_digest})
        return {"id":request_id,"state":"APPROVED","production_authorized":False}
    return router

def qualify(admin,engine,trust,headers):
    from fastapi.testclient import TestClient
    """Complete native HTTP request → independent approval → execution."""
    from .commercial_identity_execution_http_lab import make_execution_router
    with admin.begin() as c:
        install(c)
    checks=0
    with engine.begin() as c:
        for sql in ("INSERT INTO public.commercial_identity_requests SELECT * FROM public.commercial_identity_requests WHERE false",
                    "INSERT INTO public.commercial_identity_approvals SELECT * FROM public.commercial_identity_approvals WHERE false",
                    f"SELECT {ACTOR}('{A}','{ORG}',2,2147483647,'ACTIVATE','fixture-authority')"):
            expect_sqlstate(c,sql,"42501");checks+=1
    app=FastAPI()
    app.include_router(make_router(engine,trust))
    app.include_router(make_execution_router(engine,trust))
    base="/api/v1/identity/requests"
    body={"target_id":T,"action":"ACTIVATE","expected_epoch":6,"authority_ref":"fixture-authority"}
    with TestClient(app) as client:
        for h,b,status in (
            ({},body,401),(headers(epoch=1),body,403),(headers(org="foreign"),body,403),
            (headers(),{**body,"target_id":A},403),(headers(),{**body,"expected_epoch":5},403),
            (headers(),{**body,"authority_ref":"foreign"},403),(headers(),{**body,"actor":A},422)):
            require(client.post(base,headers=h,json=b).status_code==status,"Request denial mismatch");checks+=1
        created=client.post(base,headers=headers(),json=body)
        require(created.status_code==201,"Request creation failed");checks+=1
        request=created.json();url=base+"/"+request["id"];payload={"request_digest":request["request_digest"]}
        require(client.post(url+"/execution",headers=headers(),json=payload).status_code==403,"Execution without approval");checks+=1
        require(client.post(url+"/approval",headers=headers(),json=payload).status_code==403,"Self approval");checks+=1
        require(client.post(url+"/approval",headers=headers(sub=B),json={"request_digest":"a"*64}).status_code==403,"Digest substitution");checks+=1
        require(client.post(url+"/approval",headers=headers(sub=B),json=payload).status_code==201,"Independent approval failed");checks+=1
        require(client.post(url+"/approval",headers=headers(sub=B),json=payload).status_code==403,"Approval replay");checks+=1
        with admin.connect() as c:
            require(tuple(c.execute(text("SELECT u.active,e.epoch FROM public.users u JOIN public.commercial_identity_epochs e ON e.user_id=u.id WHERE u.id=:id"),{"id":T}).one())==(False,6),"Approval changed account");checks+=1
        require(client.post(url+"/execution",headers=headers(sub=B),json=payload).status_code==403,"Wrong execution actor");checks+=1
        done=client.post(url+"/execution",headers=headers(),json=payload)
        require(done.status_code==200 and done.json()["next_epoch"]==7,"Governed execution failed");checks+=1
        require(client.post(url+"/execution",headers=headers(),json=payload).status_code==403,"Execution replay");checks+=1
    with admin.connect() as c:
        require(tuple(c.execute(text("SELECT u.active,e.epoch FROM public.users u JOIN public.commercial_identity_epochs e ON e.user_id=u.id WHERE u.id=:id"),{"id":T}).one())==(True,7),"Final state mismatch");checks+=1
        require(scalar(c,"SELECT count(*) FROM public.commercial_identity_execution_receipts WHERE request_id=:id",{"id":request["id"]})==1,"Receipt mismatch");checks+=1
    return checks
