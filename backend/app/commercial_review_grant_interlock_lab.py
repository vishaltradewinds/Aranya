"""Full existing documentary writer body under governed grant revocation.

Only canonical disposable fixture; no route or new production authority.
"""
import json
from hashlib import sha256
from sqlalchemy import text
from .commercial_review_grant_native_lab import DATABASE,SCHEMA,OWNER,EXEC,REVIEW,BORG,R,TASK,ORG,T,REF,FN,RECEIPT
from .commercial_review_grant_lifecycle import Action
from .commercial_review_write_probe import DDL,REVIEWER,SAME,TABLE,FN as OLD_FN
from .commercial_task_evidence import canonical_digest
from .db_security_probe import require,scalar,expect_sqlstate

DOC=SCHEMA+".review_grant_documentary"
PACKET=SCHEMA+".review_grant_packet"
OUTCOME="grant-probe-outcome"
EVIDENCE=("grant-probe-evidence-a","grant-probe-evidence-b")
LINK=SCHEMA+".documentary_grant_version_link"

def install(c,*,TASK=TASK,DOC=DOC,PACKET=PACKET,OUTCOME=OUTCOME,EVIDENCE=EVIDENCE,canonical=False):
    require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,"aranya_lab","aranya_lab"),"Wrong fixture")
    c.execute(text("UPDATE public.work_tasks SET evidence_required=CAST(:required AS json) WHERE id=:id"),{"id":TASK,"required":json.dumps(["DOCUMENT","PHOTO"])})
    items=[]
    for eid,kind in zip(EVIDENCE,("DOCUMENT","PHOTO")):
        payload=("synthetic-"+kind).encode()
        h=sha256(payload).hexdigest()
        c.execute(text("""INSERT INTO public.evidence_objects
          (id,entity_id,evidence_type,object_uri,content_hash,mime_type,size_bytes,captured_by,captured_at,storage_status)
          VALUES (:id,:task,:kind,:uri,:hash,'application/octet-stream',:size,:owner,now(),'DB_STORED')"""),
          {"id":eid,"task":TASK,"kind":kind,"uri":"db://"+eid,"hash":h,"size":len(payload),"owner":T})
        c.execute(text("""INSERT INTO public.commercial_task_evidence
          (evidence_id,task_id,organization_id,owner_id,evidence_type,content_hash,payload)
          VALUES (:id,:task,:org,:owner,:kind,:hash,:payload)"""),
          {"id":eid,"task":TASK,"org":ORG,"owner":T,"kind":kind,"hash":h,"payload":payload})
        items.append({"id":eid,"type":kind,"sha256":h,"bytes":len(payload)})
    manifest={"version":2,"task_id":TASK,"organization_id":ORG,"owner_id":T,"required_types":["DOCUMENT","PHOTO"],"items":items}
    md=canonical_digest(manifest)
    notes="Synthetic claim"
    digest=canonical_digest({"version":2,"outcome_id":OUTCOME,"task_id":TASK,"outcome_type":"SERVICE","notes":notes,"manifest_digest":md})
    c.execute(text("""INSERT INTO public.work_outcomes(id,task_id,outcome_type,state,evidence_id,notes,created_at)
      VALUES (:id,:task,'SERVICE','CLAIMED',:anchor,:notes,now())"""),{"id":OUTCOME,"task":TASK,"anchor":EVIDENCE[0],"notes":notes})
    c.execute(text("INSERT INTO public.commercial_outcome_manifests VALUES (:id,:task,CAST(:manifest AS json),:digest)"),{"id":OUTCOME,"task":TASK,"manifest":json.dumps(manifest),"digest":md})
    c.exec_driver_sql(f"""CREATE TABLE {PACKET}(outcome_id text PRIMARY KEY,task_id text NOT NULL,owner_id text NOT NULL,
        organization_id text NOT NULL,outcome_type text NOT NULL,notes text,anchor_id text NOT NULL,anchor_hash text NOT NULL,
        outcome_digest text NOT NULL,manifest_digest text NOT NULL,manifest jsonb NOT NULL,required_types jsonb NOT NULL)""")
    c.execute(text(f"""INSERT INTO {PACKET} VALUES (:id,:task,:owner,:org,'SERVICE',:notes,:anchor,:hash,:digest,:md,
        CAST(:manifest AS jsonb),CAST(:required AS jsonb))"""),{"id":OUTCOME,"task":TASK,"owner":T,"org":ORG,"notes":notes,"anchor":EVIDENCE[0],"hash":items[0]["sha256"],"digest":digest,"md":md,"manifest":json.dumps(manifest),"required":json.dumps(manifest["required_types"])})
    c.exec_driver_sql(f"REVOKE ALL ON {PACKET} FROM PUBLIC")
    c.exec_driver_sql(f"GRANT SELECT ON {PACKET} TO {OWNER}")
    for grant in (
        "SELECT ON public.work_outcomes,public.commercial_outcome_manifests,public.commercial_task_evidence,public.evidence_objects,public.commercial_outcome_reviews",
        "UPDATE(state) ON public.work_outcomes",
        "UPDATE(mime_type) ON public.evidence_objects",
        "INSERT ON public.commercial_outcome_reviews",
    ):c.exec_driver_sql(f"GRANT {grant} TO {OWNER}")
    candidate=DDL
    for old,new in ((f"public.{OLD_FN}",DOC),(f"public.{TABLE}",PACKET),("'"+REVIEWER+"'","'"+REVIEW+"'"),("'commercial-native-reviewer'","'"+R+"'"),("'commercial-native-b'","'"+BORG+"'")):
        require(candidate.count(old)==1,"Review routine source changed")
        candidate=candidate.replace(old,new,1)
    # Remove the other synthetic login mapping; preserve the entire review body.
    other=f"        WHEN '{SAME}' THEN actor:='commercial-native-same'; org:='commercial-native-a';\n"
    require(candidate.count(other)==1,"Unexpected other reviewer")
    candidate=candidate.replace(other,"",1)
    if canonical:
        from .commercial_review_grant_native_lab import HASH
        from .commercial_review_grant_canonical_execution_lab import VER,REC
        # Existing writer holds the task and current grant locks. Require
        # migrated version/receipt agreement, then retain the version lock
        # until the evidence receipt commits. No legacy fallback.
        marker="    SELECT o.id,o.task_id,o.state,o.outcome_type,o.notes,o.evidence_id,m.manifest::jsonb AS manifest,"
        require(candidate.count(marker)==1,"Review writer guard marker changed")
        # Disposable native qualification of the exact candidate parent bindings.
        # Permanent Alembic revision and production privileges remain untouched.
        c.exec_driver_sql("ALTER TABLE public.commercial_outcome_reviews ADD CONSTRAINT uq_crg_review_binding UNIQUE(outcome_id,task_id,reviewer_id,authority_ref)")
        c.exec_driver_sql("ALTER TABLE public.commercial_review_grant_requests ADD CONSTRAINT uq_crg_issue_binding UNIQUE(id,action,authority_ref)")
        c.exec_driver_sql(f"""CREATE TABLE {LINK}(
            outcome_id varchar(40) PRIMARY KEY,
            task_id varchar(40) NOT NULL,reviewer_id varchar(40) NOT NULL,
            authority_ref varchar(500) NOT NULL,
            request_id varchar(40) NOT NULL,grant_action varchar(16) NOT NULL DEFAULT 'ISSUE',
            grant_version bigint NOT NULL,grant_digest varchar(64) NOT NULL,
            CONSTRAINT ck_crg_documentary_issue CHECK(grant_action='ISSUE' AND grant_version BETWEEN 1 AND 2147483647 AND length(grant_digest)=64),
            CONSTRAINT fk_crg_documentary_review FOREIGN KEY(outcome_id,task_id,reviewer_id,authority_ref)
                REFERENCES public.commercial_outcome_reviews(outcome_id,task_id,reviewer_id,authority_ref),
            CONSTRAINT fk_crg_documentary_issue FOREIGN KEY(request_id,grant_action,authority_ref)
                REFERENCES public.commercial_review_grant_requests(id,action,authority_ref),
            CONSTRAINT fk_crg_documentary_receipt FOREIGN KEY(request_id,task_id,reviewer_id,grant_version,grant_digest)
                REFERENCES {REC}(request_id,task_id,reviewer_id,after_version,after_digest))""")
        c.exec_driver_sql(f"REVOKE ALL ON {LINK} FROM PUBLIC")
        c.exec_driver_sql(f"GRANT INSERT,SELECT ON {LINK} TO {OWNER}")
        c.exec_driver_sql(f"CREATE TRIGGER protect_row BEFORE UPDATE OR DELETE ON {LINK} FOR EACH ROW EXECUTE FUNCTION public.aranya_guard_commercial_review_grant_receipts()")
        c.exec_driver_sql(f"CREATE TRIGGER protect_truncate BEFORE TRUNCATE ON {LINK} FOR EACH STATEMENT EXECUTE FUNCTION public.aranya_guard_commercial_review_grant_receipts()")
        declaration="    valid_id text;"
        require(candidate.count(declaration)==1,"Unexpected documentary declaration")
        candidate=candidate.replace(declaration,declaration+"\n    governed_version record;",1)
        guard=f"""    SELECT v.version,v.last_request_id,v.grant_digest INTO governed_version FROM {VER} v
          JOIN {REC} x ON (v.last_request_id,v.task_id,v.reviewer_id,v.version,v.grant_digest)=
            (x.request_id,x.task_id,x.reviewer_id,x.after_version,x.after_digest)
          WHERE v.task_id=task.id AND v.reviewer_id=actor AND v.grant_digest={HASH}(
            jsonb_build_object('schema','aranya.review-grant.snapshot.v1','task_id',task.id,
             'reviewer_id',actor,'reviewer_org',org,'active',true,'authority_ref',authority,
             'version',v.version,'exists',true)) FOR SHARE OF v;
        IF NOT FOUND THEN RAISE EXCEPTION 'Current governed review grant required' USING ERRCODE='42501'; END IF;
"""
        candidate=candidate.replace(marker,guard+marker,1)
        mutation="    UPDATE public.work_outcomes SET state='DOCUMENTED' WHERE id=p_outcome;"
        require(candidate.count(mutation)==1,"Unexpected documentary mutation")
        candidate=candidate.replace(mutation,f"""    INSERT INTO {LINK}(outcome_id,task_id,reviewer_id,authority_ref,request_id,grant_version,grant_digest)
          VALUES(p_outcome,task.id,actor,authority,governed_version.last_request_id,governed_version.version,governed_version.grant_digest);
"""+mutation,1)
    c.exec_driver_sql(candidate)
    c.exec_driver_sql(f"ALTER FUNCTION {DOC}(text,text,text) OWNER TO {OWNER}")
    c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {DOC}(text,text,text) FROM PUBLIC")
    c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {DOC}(text,text,text) TO {REVIEW}")
    return digest

def qualify(admin,executor,reviewer,seed,*,TASK=TASK,DOC=DOC,PACKET=PACKET,OUTCOME=OUTCOME,EVIDENCE=EVIDENCE,FN=FN,RECEIPT=RECEIPT,canonical=False):
    checks=0
    with admin.begin() as c:digest=install(c,TASK=TASK,DOC=DOC,PACKET=PACKET,OUTCOME=OUTCOME,EVIDENCE=EVIDENCE,canonical=canonical)
    params={"o":OUTCOME,"d":digest,"n":"Synthetic independent review"}
    statement=f"SELECT {DOC}(:o,:d,:n)"
    def state(c):
        return tuple(c.execute(text("""SELECT state,(SELECT count(*) FROM public.commercial_outcome_reviews WHERE outcome_id=:id)
            FROM public.work_outcomes WHERE id=:id"""),{"id":OUTCOME}).one())
    def receipt(c):
        return tuple(c.execute(text("SELECT * FROM public.commercial_outcome_reviews WHERE outcome_id=:id"),{"id":OUTCOME}).one())
    if canonical:
        # Alter only a synthetic grant, then restore it. The existing
        # grant flag remains active, but the governed digest must reject it.
        with admin.begin() as c:
            c.execute(text("UPDATE public.commercial_task_review_grants SET authority_ref='tampered-review' WHERE task_id=:t AND reviewer_id=:r"),{"t":TASK,"r":R})
        with reviewer.begin() as c:
            expect_sqlstate(c,f"SELECT {DOC}('{OUTCOME}','{digest}','denied')","42501");checks+=1
        with admin.begin() as c:
            require(state(c)==("CLAIMED",0),"Tampered review changed state");checks+=1
            c.execute(text("UPDATE public.commercial_task_review_grants SET authority_ref=:ref WHERE task_id=:t AND reviewer_id=:r"),{"ref":REF,"t":TASK,"r":R})
    seed("review-revoke-first",Action.REVOKE,3,True)
    with executor.begin() as c:
        expect_sqlstate(c,f"SELECT {DOC}('{OUTCOME}','{digest}','denied')","42501");checks+=1
        require(scalar(c,f"SELECT {FN}('review-revoke-first')")==4,"Revocation failed");checks+=1
        # Uncommitted revocation holds task and grant; review must not write.
        with reviewer.begin() as rc:
            rc.exec_driver_sql("SET LOCAL lock_timeout='250ms'")
            expect_sqlstate(rc,f"SELECT {DOC}('{OUTCOME}','{digest}','denied')","55P03");checks+=1
    with reviewer.begin() as c:
        expect_sqlstate(c,f"SELECT {DOC}('{OUTCOME}','{digest}','denied')","42501");checks+=1
    with admin.connect() as c:require(state(c)==("CLAIMED",0),"Denied review changed state");checks+=1
    seed("review-reissue",Action.ISSUE,4,False)
    with executor.begin() as c:require(scalar(c,f"SELECT {FN}('review-reissue')")==5,"Reissue failed");checks+=1
    seed("review-revoke-after",Action.REVOKE,5,True)
    with reviewer.connect() as c:
        tx=c.begin()
        require(c.execute(text(statement),params).scalar_one()=="DOCUMENTED","Review failed");checks+=1
        tx.rollback()
    with admin.connect() as c:
        require(state(c)==("CLAIMED",0),"Review rollback leaked");checks+=1
        if canonical:
            require(scalar(c,f"SELECT count(*) FROM {LINK}")==0,"Version link leaked on rollback");checks+=1
    with reviewer.begin() as c:
        require(c.execute(text(statement),params).scalar_one()=="DOCUMENTED","Review failed");checks+=1
        with executor.begin() as writer:
            writer.exec_driver_sql("SET LOCAL lock_timeout='250ms'")
            expect_sqlstate(writer,f"SELECT {FN}('review-revoke-after')","55P03");checks+=1
    with admin.connect() as c:
        require(state(c)==("DOCUMENTED",1),"Review did not commit");checks+=1
        original=receipt(c)
    with executor.begin() as c:require(scalar(c,f"SELECT {FN}('review-revoke-after')")==6,"Revocation after review failed");checks+=1
    with reviewer.begin() as c:expect_sqlstate(c,f"SELECT {DOC}('{OUTCOME}','{digest}','denied')","42501");checks+=1
    with admin.begin() as c:
        require(state(c)==("DOCUMENTED",1) and receipt(c)==original,"Historical receipt changed");checks+=1
        require(scalar(c,f"SELECT count(*) FROM {RECEIPT}")==6,"Grant receipts missing");checks+=1
        if canonical:
            from .commercial_review_grant_canonical_execution_lab import VER
            from .commercial_review_grant_lifecycle import Grant
            final=Grant(TASK,R,BORG,False,REF,6,True)
            require(tuple(c.execute(text(f"""SELECT g.active,v.version,v.grant_digest,v.last_request_id
               FROM public.commercial_task_review_grants g JOIN {VER} v USING(task_id,reviewer_id)
               WHERE g.task_id=:t AND g.reviewer_id=:r"""),{"t":TASK,"r":R}).one())
               ==(False,6,final.digest(),"review-revoke-after"),"Canonical post-review pointer mismatch");checks+=1
            require(scalar(c,f"SELECT count(*) FROM {RECEIPT} r JOIN {RECEIPT} p ON p.task_id=r.task_id AND p.reviewer_id=r.reviewer_id AND p.after_version=r.before_version AND p.after_digest=r.before_digest")==5,"Canonical review chain discontinuity");checks+=1
            reviewed=Grant(TASK,R,BORG,True,REF,5,True)
            require(tuple(c.execute(text(f"SELECT task_id,reviewer_id,authority_ref,request_id,grant_action,grant_version,grant_digest FROM {LINK} WHERE outcome_id=:o"),{"o":OUTCOME}).one())==(TASK,R,REF,"review-reissue","ISSUE",5,reviewed.digest()),"Review did not retain exact grant version");checks+=1
            for sql in (f"UPDATE {LINK} SET grant_version=6",f"DELETE FROM {LINK}",f"TRUNCATE {LINK}"):
                expect_sqlstate(c,sql,"23514");checks+=1
        for sql in ("UPDATE public.commercial_outcome_reviews SET note=note WHERE outcome_id='"+OUTCOME+"'","DELETE FROM public.commercial_outcome_reviews WHERE outcome_id='"+OUTCOME+"'"):
            expect_sqlstate(c,sql,"23514");checks+=1
        if canonical:
            expect_sqlstate(c,"TRUNCATE public.commercial_outcome_reviews","0A000");checks+=1
            expect_sqlstate(c,f"TRUNCATE public.commercial_outcome_reviews,{LINK}","23514");checks+=1
        else:
            expect_sqlstate(c,"TRUNCATE public.commercial_outcome_reviews","23514");checks+=1
    return checks
