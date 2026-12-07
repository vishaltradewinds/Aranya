"""Restricted executor against the canonical disposable DB at revision 0032.

The prior temporary-table probe remains a regression reference. The new
routine has no runtime route and is explicitly bounded to one synthetic pair.
"""
import time
from datetime import datetime,timezone,timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from .commercial_review_grant_native_lab import DATABASE,SCHEMA,OWNER,EXEC,REVIEW,ORG,A,T,BORG,B,R,TASK,J,REF,HASH
from .commercial_review_grant_lifecycle import Grant,GrantRequest,Action
from .db_security_probe import require,scalar,expect_sqlstate

AUTH="public.commercial_review_grant_authorities"
REQ="public.commercial_review_grant_requests"
APP="public.commercial_review_grant_approvals"
REC="public.commercial_review_grant_receipts"
VER="public.commercial_review_grant_versions"
FN=SCHEMA+".execute_canonical_review_grant"
FN_SIGNATURE="text,text,bigint,bigint"
NEW="canonical-grant-task"
FIRST="canonical-grant-first"

def install(c):
    require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,"aranya_lab","aranya_lab"),"Wrong fixture")
    require(scalar(c,"SELECT version_num FROM public.alembic_version")=="0033_forest_identity_consent","Wrong migration")
    c.execute(text("""INSERT INTO public.work_tasks(id,journey_id,task_type,title,state,evidence_required,created_at,updated_at)
        VALUES (:t,:j,'SERVICE','Canonical grant probe','EVIDENCE_PENDING','[]',now(),now())"""),{"t":NEW,"j":J})
    c.execute(text("""INSERT INTO public.work_tasks(id,journey_id,task_type,title,state,evidence_required,created_at,updated_at)
        VALUES (:t,:j,'SERVICE','First issuance probe','EVIDENCE_PENDING','[]',now(),now())"""),{"t":FIRST,"j":J})
    for task in (TASK,NEW,FIRST):
        for actor,org in ((A,ORG),(B,BORG)):
            for action in ("ISSUE","REVOKE"):
                c.execute(text(f"""INSERT INTO {AUTH}(id,actor_id,organization_id,task_id,action,authority_ref,valid_from,valid_until,active)
                    VALUES (:id,:actor,:org,:task,:action,:ref,now()-interval '1 hour',now()+interval '1 hour',true)"""),
                    {"id":f"cg-{task}-{actor==A}-{action}","actor":actor,"org":org,"task":task,"action":action,"ref":REF})
    c.exec_driver_sql(f"GRANT SELECT ON {AUTH},{REQ},{APP},{REC},{VER} TO {OWNER}")
    # PostgreSQL row-lock privileges; the definer is not a table owner.
    c.exec_driver_sql(f"GRANT UPDATE(active) ON {AUTH} TO {OWNER}")
    c.exec_driver_sql(f"GRANT INSERT ON {REC},{VER} TO {OWNER}")
    c.exec_driver_sql(f"GRANT UPDATE(version,grant_digest,last_request_id) ON {VER} TO {OWNER}")
    c.exec_driver_sql(f"""CREATE FUNCTION {FN}(p_id text,p_actor text DEFAULT NULL,p_epoch bigint DEFAULT NULL,p_exp bigint DEFAULT NULL) RETURNS bigint
      LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $canonical$
      DECLARE q record; g record; v record; present boolean; has_version boolean;
        old_version bigint; old_ref text; desired boolean; current_active boolean; new_ref text;
        p jsonb; before_state jsonb; after_state jsonb; before_hash text; after_hash text;
      BEGIN
        IF session_user<>'{EXEC}' THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        SELECT r.*,a.approver_id,a.approved_at INTO q FROM {REQ} r JOIN {APP} a
          ON a.request_id=r.id AND a.request_digest=r.request_digest WHERE r.id=p_id;
        IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        IF q.task_id NOT IN ('{NEW}','{TASK}','{FIRST}') OR q.task_org<>'{ORG}' OR q.reviewer_id<>'{R}'
          OR q.reviewer_org<>'{BORG}' OR q.initiator_id<>'{A}' OR q.approver_id<>'{B}'
          OR q.authority_ref<>'{REF}' OR q.approved_at<q.created_at OR q.approved_at>=q.expires_at
          OR q.approved_at>clock_timestamp() OR q.expires_at<=clock_timestamp()
          THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        p:=jsonb_build_object('schema','aranya.review-grant.lifecycle.v1','request_id',q.id,
          'task_id',q.task_id,'task_org',q.task_org,'reviewer_id',q.reviewer_id,'reviewer_org',q.reviewer_org,
          'initiator_id',q.initiator_id,'action',q.action,'expected_version',q.expected_version,
          'expected_grant_digest',q.expected_grant_digest,'authority_ref',q.authority_ref,
          'expires_at',extract(epoch FROM q.expires_at)::bigint);
        IF {HASH}(p)<>q.request_digest THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        PERFORM id FROM public.users WHERE id IN ('{A}','{B}','{R}','{T}') ORDER BY id FOR SHARE;
        PERFORM id FROM public.organizations WHERE id IN ('{ORG}','{BORG}') ORDER BY id FOR SHARE;
        PERFORM t.id FROM public.work_tasks t JOIN public.journeys j ON j.id=t.journey_id
          JOIN public.commercial_journey_scope s ON s.journey_id=j.id
          WHERE t.id=q.task_id AND j.id='{J}' AND s.owner_id='{T}' AND s.organization_id='{ORG}'
            AND j.stakeholder_id=s.owner_id FOR UPDATE OF t;
        IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        PERFORM j.id FROM public.journeys j JOIN public.commercial_journey_scope s ON s.journey_id=j.id
          WHERE j.id='{J}' AND j.stakeholder_id=s.owner_id AND s.owner_id='{T}' AND s.organization_id='{ORG}' FOR SHARE OF j,s;
        IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        PERFORM pg_advisory_xact_lock(hashtextextended(q.task_id||':'||q.reviewer_id,5));
        IF EXISTS(SELECT 1 FROM {REC} WHERE request_id=p_id) THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        PERFORM id FROM {AUTH} WHERE task_id=q.task_id AND action=q.action AND authority_ref=q.authority_ref ORDER BY id FOR SHARE;
        IF (SELECT count(DISTINCT a.actor_id) FROM {AUTH} a JOIN public.users u ON u.id=a.actor_id AND u.organization_id=a.organization_id
          JOIN public.organizations o ON o.id=a.organization_id WHERE a.task_id=q.task_id AND a.action=q.action AND a.authority_ref=q.authority_ref
          AND a.active AND a.valid_from<=clock_timestamp() AND a.valid_until>clock_timestamp()
          AND u.active AND u.role='ADMIN' AND o.org_type='COMMERCIAL'
          AND ((a.actor_id='{A}' AND a.organization_id='{ORG}') OR (a.actor_id='{B}' AND a.organization_id='{BORG}')))<>2
          THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        desired:=q.action='ISSUE';
        IF desired AND NOT EXISTS(SELECT 1 FROM public.users u JOIN public.organizations o ON o.id=u.organization_id
          WHERE u.id='{R}' AND u.active AND u.role='COMPLIANCE' AND o.id='{BORG}' AND o.org_type='COMMERCIAL')
          THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        SELECT * INTO g FROM public.commercial_task_review_grants WHERE task_id=q.task_id AND reviewer_id=q.reviewer_id FOR UPDATE;
        present:=FOUND;
        SELECT * INTO v FROM {VER} WHERE task_id=q.task_id AND reviewer_id=q.reviewer_id FOR UPDATE;
        has_version:=FOUND;
        IF present<>has_version OR (present AND g.reviewer_org_id<>q.reviewer_org)
          THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        old_version:=CASE WHEN present THEN v.version ELSE 0 END;
        old_ref:=CASE WHEN present THEN g.authority_ref ELSE '' END;
        current_active:=CASE WHEN present THEN g.active ELSE false END;
        before_state:=jsonb_build_object('schema','aranya.review-grant.snapshot.v1','task_id',q.task_id,
          'reviewer_id',q.reviewer_id,'reviewer_org',q.reviewer_org,'active',current_active,
          'authority_ref',old_ref,'version',old_version,'exists',present);
        before_hash:={HASH}(before_state);
        IF old_version<>q.expected_version OR old_version>=2147483647 OR before_hash<>q.expected_grant_digest
          OR (present AND v.grant_digest<>before_hash)
          OR (present AND NOT EXISTS(SELECT 1 FROM {REC} WHERE request_id=v.last_request_id
            AND task_id=q.task_id AND reviewer_id=q.reviewer_id AND after_version=old_version AND after_digest=before_hash))
          OR desired=current_active OR (NOT desired AND NOT present) OR q.expires_at<=clock_timestamp()
          THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        new_ref:=CASE WHEN desired THEN q.authority_ref ELSE old_ref END;
        after_state:=jsonb_build_object('schema','aranya.review-grant.snapshot.v1','task_id',q.task_id,
          'reviewer_id',q.reviewer_id,'reviewer_org',q.reviewer_org,'active',desired,
          'authority_ref',new_ref,'version',old_version+1,'exists',true);
        after_hash:={HASH}(after_state);
        -- The direct reference probe omits these claims before the
        -- authenticated wrapper is installed. Its login grant is revoked
        -- at wrapper installation. The wrapper must supply all three.
        IF p_actor IS NOT NULL OR p_epoch IS NOT NULL OR p_exp IS NOT NULL THEN
          IF p_actor IS NULL OR p_epoch IS NULL OR p_exp IS NULL
             OR p_actor<>q.initiator_id OR p_exp<=extract(epoch FROM clock_timestamp())
             THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
          PERFORM e.user_id FROM public.commercial_identity_epochs e
            WHERE e.user_id=p_actor AND e.epoch=p_epoch FOR SHARE OF e;
          IF NOT FOUND OR p_exp<=extract(epoch FROM clock_timestamp())
             THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        END IF;
        IF q.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        IF present THEN
          UPDATE public.commercial_task_review_grants SET active=desired,authority_ref=new_ref
            WHERE task_id=q.task_id AND reviewer_id=q.reviewer_id;
        ELSE
          INSERT INTO public.commercial_task_review_grants VALUES(q.task_id,q.reviewer_id,q.reviewer_org,true,new_ref);
        END IF;
        INSERT INTO {REC}(request_id,request_digest,task_id,reviewer_id,before_version,before_digest,after_version,after_digest,executed_at)
          VALUES(p_id,q.request_digest,q.task_id,q.reviewer_id,old_version,before_hash,old_version+1,after_hash,clock_timestamp());
        IF present THEN
          UPDATE {VER} SET version=old_version+1,grant_digest=after_hash,last_request_id=p_id
            WHERE task_id=q.task_id AND reviewer_id=q.reviewer_id AND version=old_version;
          IF NOT FOUND THEN RAISE EXCEPTION 'Conflict' USING ERRCODE='42501'; END IF;
        ELSE
          INSERT INTO {VER}(task_id,reviewer_id,version,grant_digest,last_request_id)
            VALUES(q.task_id,q.reviewer_id,1,after_hash,p_id);
        END IF;
        RETURN old_version+1;
      END $canonical$""")
    c.exec_driver_sql(f"ALTER FUNCTION {FN}({FN_SIGNATURE}) OWNER TO {OWNER}")
    c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {FN}({FN_SIGNATURE}) FROM PUBLIC")
    c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {FN}({FN_SIGNATURE}) TO {EXEC}")

def seed_request(admin,rid,action,version,active,*,task=NEW,approved=True,expired=False,forged=False):
    now=datetime.now(timezone.utc).replace(microsecond=0)
    expires=now+timedelta(seconds=-1 if expired else 300)
    created=now-timedelta(seconds=10)
    snapshot=Grant(task,R,BORG,active,REF if version else "",version,version>0)
    req=GrantRequest(rid,task,ORG,R,BORG,A,action,version,snapshot.digest(),REF,int(expires.timestamp()))
    digest="f"*64 if forged else req.digest()
    with admin.begin() as c:
        c.execute(text(f"""INSERT INTO {REQ}(id,task_id,task_org,reviewer_id,reviewer_org,initiator_id,action,expected_version,
             expected_grant_digest,authority_ref,created_at,expires_at,request_digest)
             VALUES (:id,:t,:o,:r,:ro,:a,:act,:v,:before,:ref,:created,:exp,:digest)"""),
             {"id":rid,"t":task,"o":ORG,"r":R,"ro":BORG,"a":A,"act":action.value,"v":version,
             "before":snapshot.digest(),"ref":REF,"created":created,"exp":expires,"digest":digest})
        if approved:
            c.execute(text(f"""INSERT INTO {APP}(request_id,request_digest,reviewer_org,initiator_id,reviewer_id,approver_id,approved_at)
                VALUES (:id,:digest,:ro,:a,:r,:b,:at)"""),
                {"id":rid,"digest":digest,"ro":BORG,"a":A,"r":R,"b":B,"at":created+timedelta(seconds=1)})
    return req


def qualify(admin,executor,reviewer):
    checks=0
    with admin.begin() as c:install(c)
    def seed(rid,action,version,active,**kwargs):
        return seed_request(admin,rid,action,version,active,**kwargs)
    def deny(rid):
        with executor.begin() as c:expect_sqlstate(c,f"SELECT {FN}('{rid}')","42501")
    def run(rid,version):
        with executor.begin() as c:
            c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
            require(scalar(c,f"SELECT {FN}(:id)",{"id":rid})==version,"Canonical version mismatch")
    with executor.begin() as c:
        for table in (AUTH,REQ,APP,REC,VER):
            for sql in (f"SELECT * FROM {table}",f"DELETE FROM {table} WHERE false"):
                expect_sqlstate(c,sql,"42501");checks+=1
    with reviewer.begin() as c:expect_sqlstate(c,f"SELECT {FN}('canonical-issue')","42501");checks+=1
    seed("canonical-legacy",Action.ISSUE,0,False,task=TASK);deny("canonical-legacy");checks+=1
    seed("canonical-unapproved",Action.ISSUE,0,False,approved=False);deny("canonical-unapproved");checks+=1
    seed("canonical-expired",Action.ISSUE,0,False,expired=True);deny("canonical-expired");checks+=1
    seed("canonical-forged",Action.ISSUE,0,False,forged=True);deny("canonical-forged");checks+=1
    req=seed("canonical-issue",Action.ISSUE,0,False)
    seed("canonical-stale",Action.ISSUE,0,False)
    with admin.begin() as c:c.execute(text(f"UPDATE {AUTH} SET active=false WHERE actor_id=:b AND task_id=:t"),{"b":B,"t":NEW})
    deny("canonical-issue");checks+=1
    with admin.begin() as c:c.execute(text(f"UPDATE {AUTH} SET active=true WHERE actor_id=:b AND task_id=:t"),{"b":B,"t":NEW})
    with executor.connect() as c:
        tx=c.begin();require(scalar(c,f"SELECT {FN}('canonical-issue')")==1,"Rollback execution failed");tx.rollback()
    with admin.connect() as c:
        require(scalar(c,f"SELECT count(*) FROM {REC}")==0 and scalar(c,f"SELECT count(*) FROM {VER}")==0
            and scalar(c,"SELECT count(*) FROM public.commercial_task_review_grants WHERE task_id=:t",{"t":NEW})==0,"Rollback leaked");checks+=1
    barrier=Barrier(2,timeout=15)
    def race():
        barrier.wait()
        try:run("canonical-issue",1);return "committed"
        except DBAPIError as exc:
            require(getattr(exc.orig,"sqlstate",None)=="42501","Unexpected concurrency result");return "denied"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:race(),range(2)))
    require(sorted(results)==["committed","denied"],"Canonical race failed");checks+=2
    deny("canonical-stale");checks+=1
    with admin.connect() as c:
        expected=Grant(NEW,R,BORG,True,REF,1,True)
        require(tuple(c.execute(text(f"SELECT request_digest,before_digest,after_digest FROM {REC} WHERE request_id=:id"),{"id":req.request_id}).one())
            ==(req.digest(),req.expected_grant_digest,expected.digest()),"Canonical digest mismatch");checks+=1
    seed("canonical-revoke",Action.REVOKE,1,True);run("canonical-revoke",2);checks+=1
    deny("canonical-issue");checks+=1
    seed("canonical-reissue",Action.ISSUE,2,False)
    with admin.begin() as c:c.execute(text("UPDATE public.commercial_task_review_grants SET authority_ref='tampered' WHERE task_id=:t AND reviewer_id=:r"),{"t":NEW,"r":R})
    deny("canonical-reissue");checks+=1
    with admin.begin() as c:c.execute(text("UPDATE public.commercial_task_review_grants SET authority_ref=:ref WHERE task_id=:t AND reviewer_id=:r"),{"ref":REF,"t":NEW,"r":R})
    run("canonical-reissue",3);checks+=1
    with admin.begin() as c:
        require(tuple(c.execute(text(f"""SELECT g.active,v.version,v.grant_digest,v.last_request_id
            FROM public.commercial_task_review_grants g JOIN {VER} v USING(task_id,reviewer_id)
            WHERE g.task_id=:t AND g.reviewer_id=:r"""),{"t":NEW,"r":R}).one())==(True,3,Grant(NEW,R,BORG,True,REF,3,True).digest(),"canonical-reissue"),"Pointer mismatch");checks+=1
        require(scalar(c,f"SELECT count(*) FROM {REC}")==3,"Canonical receipt count");checks+=1
        require(scalar(c,f"SELECT count(*) FROM {REC} r JOIN {REC} p ON p.task_id=r.task_id AND p.reviewer_id=r.reviewer_id AND p.after_version=r.before_version AND p.after_digest=r.before_digest")==2,"Chain discontinuity");checks+=1
        require(scalar(c,f"SELECT count(*) FROM {VER} WHERE task_id=:t",{"t":TASK})==0,"Legacy backfill occurred");checks+=1
    from .commercial_review_grant_interlock_lab import qualify as qualify_interlock
    import json
    interlock=qualify_interlock(admin,executor,reviewer,seed,TASK=NEW,
        DOC=SCHEMA+".canonical_grant_documentary",PACKET=SCHEMA+".canonical_grant_packet",
        OUTCOME="canonical-grant-outcome",EVIDENCE=("canonical-grant-evidence-a","canonical-grant-evidence-b"),
        FN=FN,RECEIPT=REC,canonical=True)
    print(json.dumps({"canonical_documentary_grant_interlock_checks":interlock,"production_authorized":False}),flush=True)
    from .commercial_review_grant_recovery_lab import prepare_canonical_link
    print(json.dumps({"canonical_link_recovery_source":prepare_canonical_link(admin),"production_authorized":False}),flush=True)
    from .commercial_review_grant_admin_http_lab import qualify as qualify_admin
    print(json.dumps({"canonical_grant_admin_http_checks":qualify_admin(admin,executor),"production_authorized":False}),flush=True)
    return checks
