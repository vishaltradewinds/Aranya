"""Canonical migration-0029 enrollment acceptance with trusted synthetic proofs.

No public proof submission, self-registration, automatic activation, or
credential issuance. Restricted service login forwards verified admin claims.
"""
from hashlib import sha256
from fastapi import FastAPI
from sqlalchemy import text
from .commercial_identity_canonical_probe import DATABASE,HTTP_ROLE,SCHEMA,OWNER,ORG,A,B
from .commercial_identity_invitation import Invitation
from .commercial_identity_request_native_lab import ACTOR,APPROVE,make_router
from .commercial_identity_canonical_probe import HTTP_FN
from .commercial_identity_execution_http_lab import make_execution_router
from .db_security_probe import require,scalar,expect_sqlstate

FN=SCHEMA+".execute_enrollment_http"
DIGEST=SCHEMA+".invitation_digest"
NEW="canonical-enrollment-new"

def install(c):
    require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,"aranya_lab","aranya_lab"),"Wrong disposable database")
    # SELECT plus a narrow UPDATE column for PostgreSQL proof row locks;
    # the routine never changes the proof, and the caller receives no grants.
    c.exec_driver_sql(f"GRANT SELECT,UPDATE(revoked) ON public.commercial_identity_enrollment_proofs TO {OWNER}")
    c.exec_driver_sql(f"GRANT SELECT,INSERT ON public.commercial_identity_bindings TO {OWNER}")
    c.exec_driver_sql(f"GRANT INSERT(id,organization_id,name,role,active,created_at) ON public.users TO {OWNER}")
    c.exec_driver_sql(f"GRANT INSERT(user_id,epoch) ON public.commercial_identity_epochs TO {OWNER}")
    c.exec_driver_sql(f"""CREATE FUNCTION {DIGEST}(p_id text,p_org text,p_target text,p_actor text,p_role text,p_binding text,p_ref text,p_expires bigint)
      RETURNS text LANGUAGE sql IMMUTABLE SET search_path=pg_catalog AS $invitation_digest$
      SELECT encode(sha256(convert_to('{{"authority_ref":'||to_json(p_ref)::text||',"expires_at":'||p_expires::text||
        ',"identity_binding":'||to_json(p_binding)::text||',"initiator_id":'||to_json(p_actor)::text||
        ',"invitation_id":'||to_json(p_id)::text||',"organization_id":'||to_json(p_org)::text||
        ',"schema":"aranya.identity.invitation.v1","target_id":'||to_json(p_target)::text||
        ',"target_role":'||to_json(p_role)::text||'}}','UTF8')),'hex')
      $invitation_digest$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {FN}(p_id text,p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_digest text)
      RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $enrollment_body$
      DECLARE q record; a record; n integer; result_hash text;
      BEGIN
        IF session_user<>'{HTTP_ROLE}' OR p_org<>'{ORG}' OR p_exp<=extract(epoch FROM clock_timestamp())
           THEN RAISE EXCEPTION 'Enrollment denied' USING ERRCODE='42501'; END IF;
        PERFORM pg_advisory_xact_lock(hashtextextended(p_id,0));
        SELECT * INTO q FROM public.commercial_identity_requests WHERE id=p_id AND organization_id=p_org
           AND action='INVITE' AND initiator_id=p_actor AND request_digest=p_digest;
        IF NOT FOUND OR q.expires_at<=clock_timestamp() OR q.created_at>clock_timestamp()
           OR q.identity_binding !~ '^[0-9a-f]{{64}}$'
           OR q.target_role NOT IN ('PRODUCER','FPO','AGGREGATOR','PROCESSOR','BUYER','TRANSPORTER','WAREHOUSE','RESEARCH')
           OR q.id !~ '^[a-z0-9-]+$' OR q.organization_id !~ '^[a-z0-9-]+$'
           OR q.target_id !~ '^[a-z0-9-]+$' OR q.initiator_id !~ '^[a-z0-9-]+$' OR q.authority_ref !~ '^[a-z0-9-]+$'
           OR extract(epoch FROM q.expires_at)<>floor(extract(epoch FROM q.expires_at))
           OR q.request_digest<>{DIGEST}(q.id,q.organization_id,q.target_id,q.initiator_id,q.target_role,q.identity_binding,
                q.authority_ref,extract(epoch FROM q.expires_at)::bigint)
           OR EXISTS(SELECT 1 FROM public.commercial_identity_execution_receipts WHERE request_id=p_id)
           THEN RAISE EXCEPTION 'Invitation unavailable' USING ERRCODE='42501'; END IF;
        SELECT * INTO a FROM public.commercial_identity_approvals WHERE request_id=p_id AND request_digest=p_digest;
        IF NOT FOUND OR a.approver_id IN(q.initiator_id,q.target_id) OR q.initiator_id=q.target_id
           OR a.approved_at<q.created_at OR a.approved_at>=q.expires_at OR a.approved_at>clock_timestamp()
           THEN RAISE EXCEPTION 'Independent approval required' USING ERRCODE='42501'; END IF;
        -- Serialize across competing requests sharing a target or binding.
        PERFORM pg_advisory_xact_lock(hashtextextended('enroll-target:'||q.target_id,1));
        PERFORM pg_advisory_xact_lock(hashtextextended('enroll-binding:'||q.identity_binding,2));
        PERFORM id FROM public.users WHERE id IN(q.initiator_id,a.approver_id) ORDER BY id FOR UPDATE;
        PERFORM {ACTOR}(p_actor,p_org,p_epoch,p_exp,'INVITE',q.authority_ref);
        PERFORM id FROM public.organizations WHERE id=q.organization_id AND org_type='COMMERCIAL' FOR SHARE;
        IF NOT FOUND THEN RAISE EXCEPTION 'Organization denied' USING ERRCODE='42501'; END IF;
        PERFORM id FROM public.commercial_identity_authorities WHERE user_id IN(q.initiator_id,a.approver_id)
           AND organization_id=p_org ORDER BY id FOR SHARE;
        SELECT count(DISTINCT u.id) INTO n FROM public.users u
          JOIN public.commercial_identity_authorities g ON g.user_id=u.id AND g.organization_id=u.organization_id
          WHERE u.id IN(q.initiator_id,a.approver_id) AND u.active AND u.role='ADMIN' AND u.organization_id=p_org
          AND g.scope='INVITE' AND g.authority_ref=q.authority_ref AND g.active
          AND g.valid_from<=clock_timestamp() AND g.valid_until>clock_timestamp();
        IF n<>2 THEN RAISE EXCEPTION 'Enrollment authority denied' USING ERRCODE='42501'; END IF;
        PERFORM request_id FROM public.commercial_identity_enrollment_proofs WHERE request_id=p_id
           AND binding=q.identity_binding AND NOT revoked AND verified_at<=clock_timestamp()
           AND valid_until>clock_timestamp() FOR SHARE;
        IF NOT FOUND OR q.expires_at<=clock_timestamp() OR p_exp<=extract(epoch FROM clock_timestamp())
           OR EXISTS(SELECT 1 FROM public.users WHERE id=q.target_id)
           OR EXISTS(SELECT 1 FROM public.commercial_identity_bindings WHERE binding=q.identity_binding)
           THEN RAISE EXCEPTION 'Identity proof unavailable' USING ERRCODE='42501'; END IF;
        INSERT INTO public.users(id,organization_id,name,role,active,created_at)
           VALUES(q.target_id,q.organization_id,'Synthetic enrolled stakeholder',q.target_role,false,clock_timestamp());
        INSERT INTO public.commercial_identity_epochs VALUES(q.target_id,0);
        INSERT INTO public.commercial_identity_bindings(user_id,binding,request_id,bound_at)
           VALUES(q.target_id,q.identity_binding,p_id,clock_timestamp());
        result_hash:=encode(sha256(convert_to(q.request_digest||':0:INVITE','UTF8')),'hex');
        INSERT INTO public.commercial_identity_execution_receipts(request_id,target_id,request_digest,result_digest,before_epoch,after_epoch,executed_at)
           VALUES(p_id,q.target_id,q.request_digest,result_hash,NULL,0,clock_timestamp());
        RETURN 0;
      END $enrollment_body$""")
    for fn,sig,expose in ((DIGEST,"text,text,text,text,text,text,text,bigint",False),(FN,"text,text,text,bigint,bigint,text",True)):
        c.exec_driver_sql(f"ALTER FUNCTION {fn}({sig}) OWNER TO {OWNER}")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}({sig}) FROM PUBLIC")
        if expose:c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {fn}({sig}) TO {HTTP_ROLE}")

def install_invitation_workflow(c):
    create=SCHEMA+".create_invitation"
    approve=SCHEMA+".approve_governed_request"
    execute=SCHEMA+".execute_governed_request"
    c.exec_driver_sql(f"""CREATE FUNCTION {create}(p_id text,p_actor text,p_org text,p_epoch bigint,p_exp bigint,
      p_target text,p_role text,p_binding text,p_ref text) RETURNS text
      LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $invite_create$
      DECLARE expires bigint; d text;
      BEGIN
        IF p_actor=p_target OR p_id !~ '^[a-z0-9-]{{1,40}}$' OR p_target !~ '^[a-z0-9-]{{1,40}}$'
           OR p_ref !~ '^[a-z0-9-]+$' OR length(p_ref) NOT BETWEEN 1 AND 256 OR p_binding !~ '^[0-9a-f]{{64}}$'
           OR p_role NOT IN ('PRODUCER','FPO','AGGREGATOR','PROCESSOR','BUYER','TRANSPORTER','WAREHOUSE','RESEARCH')
           THEN RAISE EXCEPTION 'Invitation denied' USING ERRCODE='42501'; END IF;
        PERFORM pg_advisory_xact_lock(hashtextextended('enroll-target:'||p_target,1));
        PERFORM pg_advisory_xact_lock(hashtextextended('enroll-binding:'||p_binding,2));
        PERFORM id FROM public.users WHERE id=p_actor FOR UPDATE;
        PERFORM {ACTOR}(p_actor,p_org,p_epoch,p_exp,'INVITE',p_ref);
        PERFORM id FROM public.organizations WHERE id=p_org AND org_type='COMMERCIAL' FOR SHARE;
        IF NOT FOUND OR EXISTS(SELECT 1 FROM public.users WHERE id=p_target)
           OR EXISTS(SELECT 1 FROM public.commercial_identity_bindings WHERE binding=p_binding)
           OR EXISTS(SELECT 1 FROM public.commercial_identity_requests r
              WHERE r.action='INVITE' AND (r.target_id=p_target OR r.identity_binding=p_binding)
              AND r.expires_at>clock_timestamp())
           OR p_exp<=extract(epoch FROM clock_timestamp())
           THEN RAISE EXCEPTION 'Invitation denied' USING ERRCODE='42501'; END IF;
        expires:=floor(extract(epoch FROM clock_timestamp()))::bigint+300;
        d:={DIGEST}(p_id,p_org,p_target,p_actor,p_role,p_binding,p_ref,expires);
        INSERT INTO public.commercial_identity_requests(id,organization_id,initiator_id,target_id,action,
          target_role,identity_binding,authority_ref,request_digest,created_at,expires_at)
          VALUES(p_id,p_org,p_actor,p_target,'INVITE',p_role,p_binding,p_ref,d,clock_timestamp(),to_timestamp(expires));
        RETURN d;
      END $invite_create$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {approve}(p_id text,p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_digest text)
      RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $invite_approve$
      DECLARE q record;
      BEGIN
        PERFORM pg_advisory_xact_lock(hashtextextended(p_id,0));
        SELECT * INTO q FROM public.commercial_identity_requests WHERE id=p_id AND organization_id=p_org;
        IF NOT FOUND THEN RAISE EXCEPTION 'Approval denied' USING ERRCODE='42501'; END IF;
        IF q.action<>'INVITE' THEN
          PERFORM {APPROVE}(p_id,p_actor,p_org,p_epoch,p_exp,p_digest); RETURN;
        END IF;
        IF q.expires_at<=clock_timestamp() OR p_actor IN(q.initiator_id,q.target_id)
           OR p_digest<>q.request_digest OR q.request_digest<>{DIGEST}(q.id,q.organization_id,q.target_id,q.initiator_id,
              q.target_role,q.identity_binding,q.authority_ref,extract(epoch FROM q.expires_at)::bigint)
           OR EXISTS(SELECT 1 FROM public.commercial_identity_approvals WHERE request_id=p_id)
           OR EXISTS(SELECT 1 FROM public.commercial_identity_execution_receipts WHERE request_id=p_id)
           THEN RAISE EXCEPTION 'Approval denied' USING ERRCODE='42501'; END IF;
        PERFORM pg_advisory_xact_lock(hashtextextended('enroll-target:'||q.target_id,1));
        PERFORM pg_advisory_xact_lock(hashtextextended('enroll-binding:'||q.identity_binding,2));
        PERFORM id FROM public.users WHERE id IN(q.initiator_id,p_actor) ORDER BY id FOR UPDATE;
        PERFORM {ACTOR}(p_actor,p_org,p_epoch,p_exp,'INVITE',q.authority_ref);
        PERFORM g.id FROM public.commercial_identity_authorities g JOIN public.users u ON u.id=g.user_id
          AND u.organization_id=g.organization_id WHERE u.id=q.initiator_id AND u.active AND u.role='ADMIN'
          AND u.organization_id=p_org AND g.active AND g.scope='INVITE' AND g.authority_ref=q.authority_ref
          AND g.valid_from<=clock_timestamp() AND g.valid_until>clock_timestamp() FOR SHARE OF g;
        IF NOT FOUND THEN RAISE EXCEPTION 'Initiator authority denied' USING ERRCODE='42501'; END IF;
        PERFORM request_id FROM public.commercial_identity_enrollment_proofs WHERE request_id=p_id
          AND binding=q.identity_binding AND NOT revoked AND verified_at<=clock_timestamp()
          AND valid_until>clock_timestamp() FOR SHARE;
        IF NOT FOUND OR q.expires_at<=clock_timestamp() OR p_exp<=extract(epoch FROM clock_timestamp())
           OR EXISTS(SELECT 1 FROM public.users WHERE id=q.target_id)
           OR EXISTS(SELECT 1 FROM public.commercial_identity_bindings WHERE binding=q.identity_binding)
           THEN RAISE EXCEPTION 'Approval denied' USING ERRCODE='42501'; END IF;
        INSERT INTO public.commercial_identity_approvals VALUES(p_id,p_actor,p_digest,clock_timestamp());
      END $invite_approve$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {execute}(p_id text,p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_digest text)
      RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $governed_execute$
      DECLARE action text;
      BEGIN
        SELECT r.action INTO action FROM public.commercial_identity_requests r WHERE id=p_id AND organization_id=p_org;
        IF NOT FOUND THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
        IF action='INVITE' THEN RETURN {FN}(p_id,p_actor,p_org,p_epoch,p_exp,p_digest); END IF;
        RETURN {HTTP_FN}(p_id,p_actor,p_org,p_epoch,p_exp,p_digest);
      END $governed_execute$""")
    for fn,sig in ((create,"text,text,text,bigint,bigint,text,text,text,text"),
                   (approve,"text,text,text,bigint,bigint,text"),(execute,"text,text,text,bigint,bigint,text")):
        c.exec_driver_sql(f"ALTER FUNCTION {fn}({sig}) OWNER TO {OWNER}")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}({sig}) FROM PUBLIC")
        c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {fn}({sig}) TO {HTTP_ROLE}")

def qualify_invitation_workflow(admin,engine,trust,headers):
    from fastapi.testclient import TestClient
    target="canonical-enroll-api-new"
    binding=sha256(b"canonical-enroll-api-binding").hexdigest()
    app=FastAPI()
    app.include_router(make_router(engine,trust,enrollment_lab=True))
    app.include_router(make_execution_router(engine,trust,enrollment_lab=True))
    base="/api/v1/identity/requests"
    body={"action":"INVITE","target_id":target,"target_role":"FPO","identity_binding":binding,"authority_ref":"fixture-authority"}
    checks=0
    with TestClient(app) as client:
        def post(url,h,b,status):
            nonlocal checks
            response=client.post(url,headers=h,json=b)
            require(response.status_code==status,f"Governed invitation expected {status}, got {response.status_code}")
            checks+=1
            return response.json()
        for h,b,status in (({},body,401),(headers(epoch=1),body,403),(headers(org="foreign"),body,403),
                           (headers(),{**body,"target_role":"ADMIN"},422),(headers(),{**body,"proof_verified":True},422),
                           (headers(),{**body,"target_id":A},403),(headers(),{**body,"authority_ref":"other"},403)):
            post(base,h,b,status)
        created=post(base,headers(),body,201)
        rid=created["id"];url=base+"/"+rid;payload={"request_digest":created["request_digest"]}
        def entry(h):
            nonlocal checks
            response=client.get(base,headers=h)
            require(response.status_code==200,"Dashboard unavailable");checks+=1
            data=response.json()
            require(data["access_profile"]=="GOVERNED_IDENTITY_LAB" and data["production_authorized"] is False,"Dashboard profile mismatch")
            return next(x for x in data["requests"] if x["id"]==rid)
        require(not entry(headers())["can_approve"] and not entry(headers(sub=B))["can_approve"],"Premature approval capability");checks+=1
        post(base,headers(),body,403)
        post(url+"/execution",headers(),payload,403)
        post(url+"/approval",headers(),payload,403)
        post(url+"/approval",headers(sub=B),payload,403)
        with admin.begin() as c:
            c.execute(text("""INSERT INTO public.commercial_identity_enrollment_proofs
              (request_id,binding,provider_reference,verified_at,valid_until,revoked)
              VALUES (:id,:binding,'synthetic-provider-proof',now(),now()+interval '1 hour',false)"""),{"id":rid,"binding":binding})
            require(scalar(c,"SELECT count(*) FROM public.users WHERE id=:id",{"id":target})==0,"Premature registration");checks+=1
        require(entry(headers(sub=B))["can_approve"] is True,"Approval capability missing");checks+=1
        post(url+"/approval",headers(sub=B),{"request_digest":"a"*64},403)
        post(url+"/approval",headers(sub=B),payload,201)
        require(entry(headers())["can_execute"] and not entry(headers(sub=B))["can_execute"],"Execution capability mismatch");checks+=1
        post(url+"/approval",headers(sub=B),payload,403)
        post(url+"/execution",headers(sub=B),payload,403)
        with admin.begin() as c:
            c.execute(text("UPDATE public.commercial_identity_enrollment_proofs SET revoked=true WHERE request_id=:id"),{"id":rid})
        post(url+"/execution",headers(),payload,403)
        with admin.begin() as c:
            c.execute(text("UPDATE public.commercial_identity_enrollment_proofs SET revoked=false WHERE request_id=:id"),{"id":rid})
        require(post(url+"/execution",headers(),payload,200)["next_epoch"]==0,"Wrong enrollment epoch")
        response=client.get(url+"/receipt",headers=headers())
        require(response.status_code==200 and response.json()["target_id"]==target and response.json()["before_epoch"] is None and response.json()["after_epoch"]==0,"Receipt mismatch");checks+=1
        post(url+"/execution",headers(),payload,403)
        with admin.connect() as c:
            require(tuple(c.execute(text("SELECT u.active,e.epoch,u.role FROM public.users u JOIN public.commercial_identity_epochs e ON e.user_id=u.id WHERE u.id=:id"),{"id":target}).one())==(False,0,"FPO"),"Wrong enrolled state");checks+=1
        activated=post(base,headers(),{"action":"ACTIVATE","target_id":target,"expected_epoch":0,"authority_ref":"fixture-authority"},201)
        url=base+"/"+activated["id"];payload={"request_digest":activated["request_digest"]}
        post(url+"/execution",headers(),payload,403)
        post(url+"/approval",headers(sub=B),payload,201)
        require(post(url+"/execution",headers(),payload,200)["next_epoch"]==1,"Wrong activation epoch")
        with admin.connect() as c:
            require(tuple(c.execute(text("SELECT u.active,e.epoch FROM public.users u JOIN public.commercial_identity_epochs e ON e.user_id=u.id WHERE u.id=:id"),{"id":target}).one())==(True,1),"Wrong activated state");checks+=1
            require(scalar(c,"SELECT count(*) FROM public.commercial_identity_execution_receipts WHERE target_id=:id",{"id":target})==2,"Receipt count mismatch");checks+=1
    return checks

def qualify(admin,engine,trust,headers):
    from fastapi.testclient import TestClient
    valid_binding=sha256(b"canonical-enrollment-synthetic-binding").hexdigest()
    with admin.begin() as c:
        install(c)
        install_invitation_workflow(c)
        from .commercial_identity_dashboard_native_lab import install as install_dashboard
        install_dashboard(c)
        for actor in (A,B):
            c.execute(text("""INSERT INTO public.commercial_identity_authorities
              (id,user_id,organization_id,authority_ref,scope,valid_from,valid_until,active)
              VALUES (:id,:actor,:org,'fixture-authority','INVITE',now()-interval '1 hour',now()+interval '1 hour',true)"""),
              {"id":actor+"-invite","actor":actor,"org":ORG})
        expires=int(scalar(c,"SELECT floor(extract(epoch FROM clock_timestamp()))::bigint"))+300
        fixtures={}
        for name,target,approver,proof in (
            ("valid",NEW,B,"valid"),("missing","canonical-enroll-missing",B,"missing"),
            ("revoked","canonical-enroll-revoked",B,"revoked"),("expired","canonical-enroll-expired",B,"expired"),
            ("self","canonical-enroll-self",A,"valid"),("unapproved","canonical-enroll-unapproved",None,"valid"),
            ("forged","canonical-enroll-forged",B,"valid"),("duplicate","canonical-enroll-duplicate",B,"valid")):
            rid="canonical-enroll-"+name
            binding=valid_binding if name in ("valid","duplicate") else sha256(name.encode()).hexdigest()
            req=Invitation(rid,ORG,target,A,"PRODUCER",binding,"fixture-authority",expires)
            digest=req.digest() if name!="forged" else "a"*64
            fixtures[name]=(rid,digest,target,binding)
            c.execute(text("""INSERT INTO public.commercial_identity_requests
              (id,organization_id,initiator_id,target_id,action,target_role,identity_binding,authority_ref,request_digest,created_at,expires_at)
              VALUES (:id,:org,:actor,:target,'INVITE','PRODUCER',:binding,'fixture-authority',:digest,now(),to_timestamp(:expires))"""),
              {"id":rid,"org":ORG,"actor":A,"target":target,"binding":binding,"digest":digest,"expires":expires})
            if approver:
                c.execute(text("INSERT INTO public.commercial_identity_approvals VALUES (:id,:actor,:digest,clock_timestamp())"),
                          {"id":rid,"actor":approver,"digest":digest})
            if proof!="missing":
                c.execute(text("""INSERT INTO public.commercial_identity_enrollment_proofs
                   (request_id,binding,provider_reference,verified_at,valid_until,revoked)
                   VALUES (:id,:binding,'synthetic-provider-proof',now()-interval '2 hours',
                           CASE WHEN :expired THEN now()-interval '1 hour' ELSE now()+interval '1 hour' END,:revoked)"""),
                          {"id":rid,"binding":binding,"expired":proof=="expired","revoked":proof=="revoked"})
    checks=0
    with engine.begin() as c:
        for sql in ("SELECT * FROM public.commercial_identity_enrollment_proofs",
                    "UPDATE public.commercial_identity_enrollment_proofs SET revoked=false WHERE false",
                    "INSERT INTO public.commercial_identity_bindings SELECT * FROM public.commercial_identity_bindings WHERE false",
                    "INSERT INTO public.users SELECT * FROM public.users WHERE false"):
            expect_sqlstate(c,sql,"42501");checks+=1
    app=FastAPI()
    app.include_router(make_execution_router(engine,trust,enrollment_lab=True))
    base="/api/v1/identity/requests/"
    def state():
        with admin.connect() as c:
            return tuple(c.execute(text("""SELECT
              (SELECT active FROM public.users WHERE id=:id),
              (SELECT epoch FROM public.commercial_identity_epochs WHERE user_id=:id),
              (SELECT count(*) FROM public.commercial_identity_bindings WHERE user_id=:id),
              (SELECT count(*) FROM public.commercial_identity_execution_receipts WHERE target_id=:id)"""),{"id":NEW}).one())
    with TestClient(app) as client:
        def post(name,h,expected,digest=None):
            nonlocal checks
            rid,d,_,_=fixtures[name]
            response=client.post(base+rid+"/execution",headers=h,json={"request_digest":digest or d})
            require(response.status_code==expected,f"Enrollment HTTP {name}: expected {expected}, got {response.status_code}")
            checks+=1
            return response
        for h,status in (({},401),(headers(epoch=1),403),(headers(sub=B),403),(headers(org="foreign"),403),(headers(role="PRODUCER"),403)):
            post("valid",h,status)
        post("valid",headers(),403,"b"*64)
        for name in ("missing","revoked","expired","self","unapproved","forged"):
            post(name,headers(),403)
        require(state()==(None,None,0,0),"Denied enrollment mutated state");checks+=1
        require(post("valid",headers(),200).json()["next_epoch"]==0,"Wrong initial epoch")
        require(state()==(False,0,1,1),"Canonical inactive enrollment mismatch");checks+=1
        post("valid",headers(),403)
        post("duplicate",headers(),403)
        require(state()==(False,0,1,1),"Replay altered enrollment");checks+=1
    # Reuse the existing activation request/approval/execution API separately.
    activation=FastAPI()
    activation.include_router(make_router(engine,trust))
    activation.include_router(make_execution_router(engine,trust))
    with TestClient(activation) as client:
        created=client.post(base.rstrip("/"),headers=headers(),json={"target_id":NEW,"action":"ACTIVATE","expected_epoch":0,"authority_ref":"fixture-authority"})
        require(created.status_code==201,"Separate activation request failed");checks+=1
        req=created.json();url=base+req["id"];body={"request_digest":req["request_digest"]}
        require(client.post(url+"/execution",headers=headers(),json=body).status_code==403,"Activation without approval");checks+=1
        require(client.post(url+"/approval",headers=headers(sub=B),json=body).status_code==201,"Independent activation approval failed");checks+=1
        require(client.post(url+"/execution",headers=headers(),json=body).status_code==200,"Activation failed");checks+=1
        require(state()==(True,1,1,2),"Activation final state mismatch");checks+=1
    workflow_checks=qualify_invitation_workflow(admin,engine,trust,headers)
    print({"canonical_invitation_workflow_checks":workflow_checks,"production_authorized":False})
    return checks
