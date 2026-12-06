"""PostgreSQL qualification of uninstalled canonical grant persistence.

Disposable canonical DB only. Existing grant rows are never changed by this
probe; temporary canonical-named tables are created empty and removed.
This is schema/guard qualification, not a deployed migration or executor.
"""
from datetime import datetime,timezone,timedelta
from sqlalchemy import text,inspect
from sqlalchemy.exc import DBAPIError
from .commercial_review_grant_persistence_candidate import candidate_metadata,candidate_tables,PREFIX,IMMUTABLE
from .commercial_review_grant_native_lab import DATABASE,ORG,A,BORG,B,R,TASK,REF
from .commercial_review_grant_lifecycle import Grant,GrantRequest,Action
from .db_security_probe import require,scalar,expect_sqlstate

def qualify(admin,executor,reviewer):
    m=candidate_metadata()
    tables=candidate_tables(m)
    checks=0
    def check(ok,message):
        nonlocal checks
        require(ok,message);checks+=1
    def grants(c):
        return [tuple(row) for row in c.execute(text("SELECT * FROM public.commercial_task_review_grants ORDER BY task_id,reviewer_id"))]
    def history(c):
        return [tuple(row) for row in c.execute(text("SELECT * FROM public.commercial_outcome_reviews ORDER BY outcome_id"))]
    def insert(c,table,values):
        c.execute(m.tables[PREFIX+table].insert(),values)
    def denied(c,table,values,state):
        nonlocal checks
        sp=c.begin_nested()
        try:insert(c,table,values)
        except DBAPIError as exc:
            sp.rollback()
            require(getattr(exc.orig,"sqlstate",None)==state,"Unexpected persistence rejection")
        else:
            sp.rollback();raise RuntimeError("Forbidden persistence write")
        checks+=1
    with admin.begin() as c:
        require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,"aranya_lab","aranya_lab"),"Wrong fixture")
        original=grants(c);historical=history(c)
        require(len(original)>0 and len(historical)>0,"Populated fixture required")
        check(all(not inspect(c).has_table(t.name,schema="public") for t in tables),"Candidate already installed")
        m.create_all(c,tables=tables,checkfirst=False)
        check(len(tables)==5 and all(inspect(c).has_table(t.name,schema="public") for t in tables),"Candidate installation failed")
        for t in tables:
            c.exec_driver_sql(f"REVOKE ALL ON public.{t.name} FROM PUBLIC")
        for suffix in IMMUTABLE:
            table=PREFIX+suffix
            fn="public.guard_"+table
            c.exec_driver_sql(f"""CREATE FUNCTION {fn}() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $guard$
                BEGIN RAISE EXCEPTION 'Protected grant decision' USING ERRCODE='23514'; END $guard$""")
            c.exec_driver_sql(f"CREATE TRIGGER protect_row BEFORE UPDATE OR DELETE ON public.{table} FOR EACH ROW EXECUTE FUNCTION {fn}()")
            c.exec_driver_sql(f"CREATE TRIGGER protect_truncate BEFORE TRUNCATE ON public.{table} FOR EACH STATEMENT EXECUTE FUNCTION {fn}()")
            c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}() FROM PUBLIC")
        check(all(scalar(c,"SELECT count(*) FROM public."+t.name)==0 for t in tables),"Implicit authority or version")
        check(grants(c)==original and history(c)==historical,"Installation changed legacy records")
    try:
        for login in (executor,reviewer):
            with login.begin() as c:
                for t in tables:
                    for sql in (f"SELECT * FROM public.{t.name}",f"DELETE FROM public.{t.name} WHERE false"):
                        expect_sqlstate(c,sql,"42501");checks+=1
        with admin.begin() as c:
            now=datetime.now(timezone.utc).replace(microsecond=0)
            expires=now+timedelta(minutes=5)
            # Seed only a proposed synthetic first-decision history. Existing
            # operational grant is already inactive at fixture version six;
            # this probe does not claim that it was issued by these records.
            absent=Grant(TASK,R,BORG,False,"",0,False)
            active=Grant(TASK,R,BORG,True,REF,1,True)
            req=GrantRequest("persistence-probe",TASK,ORG,R,BORG,A,Action.ISSUE,0,absent.digest(),REF,int(expires.timestamp()))
            q=dict(id=req.request_id,task_id=TASK,task_org=ORG,reviewer_id=R,reviewer_org=BORG,
                initiator_id=A,action="ISSUE",expected_version=0,expected_grant_digest=absent.digest(),
                authority_ref=REF,created_at=now,expires_at=expires,request_digest=req.digest())
            approval=dict(request_id=req.request_id,request_digest=req.digest(),reviewer_org=BORG,
                initiator_id=A,reviewer_id=R,approver_id=B,approved_at=now)
            receipt=dict(request_id=req.request_id,request_digest=req.digest(),task_id=TASK,reviewer_id=R,
                before_version=0,before_digest=absent.digest(),after_version=1,after_digest=active.digest(),executed_at=now)
            pointer=dict(task_id=TASK,reviewer_id=R,version=1,grant_digest=active.digest(),last_request_id=req.request_id)
            # All schema mutation tests are rolled back, so no fabricated
            # historical version is left attached to an existing grant.
            transaction=c.begin_nested()
            try:
                denied(c,"requests",{**q,"task_org":BORG},"23514")
                denied(c,"requests",{**q,"action":"REVOKE"},"23514")
                insert(c,"requests",q)
                denied(c,"approvals",{**approval,"approver_id":A},"23514")
                denied(c,"approvals",{**approval,"request_digest":"a"*64},"23503")
                denied(c,"receipts",receipt,"23503")
                insert(c,"approvals",approval)
                denied(c,"receipts",{**receipt,"before_digest":"a"*64},"23503")
                denied(c,"receipts",{**receipt,"after_version":2},"23514")
                insert(c,"receipts",receipt)
                denied(c,"versions",{**pointer,"grant_digest":"b"*64},"23503")
                denied(c,"versions",{**pointer,"version":2},"23503")
                insert(c,"versions",pointer)
                check(scalar(c,"SELECT count(*) FROM public."+PREFIX+"versions")==1,"Receipt pointer unavailable")
                # A different request cannot fabricate a second version 1.
                q2={**q,"id":"persistence-duplicate","request_digest":"d"*64}
                a2={**approval,"request_id":q2["id"],"request_digest":q2["request_digest"]}
                r2={**receipt,"request_id":q2["id"],"request_digest":q2["request_digest"]}
                insert(c,"requests",q2);insert(c,"approvals",a2)
                denied(c,"receipts",r2,"23505")
                for suffix,key in (("requests","id"),("approvals","request_id"),("receipts","request_id")):
                    for sql in (f"UPDATE public.{PREFIX+suffix} SET {key}={key}",f"DELETE FROM public.{PREFIX+suffix}"):
                        expect_sqlstate(c,sql,"23514");checks+=1
                expect_sqlstate(c,"TRUNCATE public."+PREFIX+"requests","0A000");checks+=1
                expect_sqlstate(c,"TRUNCATE "+",".join("public."+PREFIX+n for n in ("requests","approvals","receipts","versions")),"23514");checks+=1
            finally:transaction.rollback()
            check(all(scalar(c,"SELECT count(*) FROM public."+t.name)==0 for t in tables),"Rollback leaked candidate records")
            check(grants(c)==original and history(c)==historical,"Qualification changed historical records")
        return checks
    finally:
        with admin.begin() as c:
            m.drop_all(c,tables=tables,checkfirst=False)
            for suffix in IMMUTABLE:
                c.exec_driver_sql(f"DROP FUNCTION public.guard_{PREFIX+suffix}()")
            require(grants(c)==original and history(c)==historical,"Cleanup changed canonical records")
            require(all(not inspect(c).has_table(t.name,schema="public") for t in tables),"Candidate tables leaked")
