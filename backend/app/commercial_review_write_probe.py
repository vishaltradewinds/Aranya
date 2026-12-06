"""Synthetic restricted documentary receipt mediation, with trusted assembly.

Only disposable lab. The owner assembles a single v2 review packet using the
existing canonical implementation. The temporary execution routine revalidates
the packet and current authority under locks as a constrained NOLOGIN role; it is not a production definer,
independent verifier service or replacement for the review API.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from secrets import token_hex
import json
from sqlalchemy import create_engine,text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from .auth import Principal,Role,issue_token
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role

REVIEWER="aranya_probe_review_writer_b"
SAME="aranya_probe_review_writer_a"
ROLES=(REVIEWER,SAME)
DEFINER='aranya_probe_review_definer'
TABLE="aranya_probe_review_packet"
FN="aranya_probe_documentary_review"
CALL=text(f"SELECT public.{FN}(:outcome,:digest,:note)")
DDL=f"""
CREATE FUNCTION public.{FN}(p_outcome text,p_digest text,p_note text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE
    actor text;
    org text;
    pkt record;
    task record;
    claim record;
    authority text;
    item jsonb;
    valid_id text;
BEGIN
    CASE session_user
        WHEN '{REVIEWER}' THEN actor:='commercial-native-reviewer'; org:='commercial-native-b';
        WHEN '{SAME}' THEN actor:='commercial-native-same'; org:='commercial-native-a';
        ELSE RAISE EXCEPTION 'Review authority required' USING ERRCODE='42501';
    END CASE;
    PERFORM 1 FROM public.users u JOIN public.organizations o ON o.id=u.organization_id
        WHERE u.id=actor AND u.organization_id=org AND u.active AND u.role='COMPLIANCE'
          AND o.org_type<>'FOREST_DEPARTMENT' FOR SHARE OF u,o;
    IF NOT FOUND THEN RAISE EXCEPTION 'Review authority required' USING ERRCODE='42501'; END IF;
    SELECT * INTO pkt FROM public.{TABLE} WHERE outcome_id=p_outcome;
    IF NOT FOUND THEN RAISE EXCEPTION 'Review authority required' USING ERRCODE='42501'; END IF;
    SELECT t.id,t.state,t.evidence_required,s.owner_id,s.organization_id INTO task
      FROM public.work_tasks t JOIN public.journeys j ON j.id=t.journey_id
      JOIN public.commercial_journey_scope s ON s.journey_id=j.id AND s.owner_id=j.stakeholder_id
      WHERE t.id=pkt.task_id AND s.owner_id<>actor AND s.organization_id<>org FOR UPDATE OF t;
    IF NOT FOUND THEN RAISE EXCEPTION 'Review authority required' USING ERRCODE='42501'; END IF;
    SELECT g.authority_ref INTO authority FROM public.commercial_task_review_grants g
      WHERE g.task_id=task.id AND g.reviewer_id=actor AND g.reviewer_org_id=org
        AND g.active AND btrim(g.authority_ref)<>'' FOR SHARE OF g;
    IF NOT FOUND THEN RAISE EXCEPTION 'Review authority required' USING ERRCODE='42501'; END IF;
    SELECT o.id,o.task_id,o.state,o.outcome_type,o.notes,o.evidence_id,m.manifest::jsonb AS manifest,
        m.manifest_digest INTO claim
      FROM public.work_outcomes o JOIN public.commercial_outcome_manifests m
        ON m.outcome_id=o.id AND m.task_id=o.task_id
      WHERE o.id=p_outcome AND o.task_id=task.id FOR UPDATE OF o;
    IF NOT FOUND THEN RAISE EXCEPTION 'Review packet unavailable' USING ERRCODE='23514'; END IF;
    IF task.state<>'EVIDENCE_PENDING' OR claim.state<>'CLAIMED'
      OR p_digest IS DISTINCT FROM pkt.outcome_digest
      OR p_note IS NULL OR length(btrim(p_note)) NOT BETWEEN 1 AND 1000
      OR claim.outcome_type IS DISTINCT FROM pkt.outcome_type
      OR claim.notes IS DISTINCT FROM pkt.notes
      OR claim.evidence_id IS DISTINCT FROM pkt.anchor_id
      OR claim.manifest IS DISTINCT FROM pkt.manifest
      OR claim.manifest_digest IS DISTINCT FROM pkt.manifest_digest
      OR task.evidence_required::jsonb IS DISTINCT FROM pkt.required_types
      OR task.owner_id IS DISTINCT FROM pkt.owner_id OR task.organization_id IS DISTINCT FROM pkt.organization_id
      OR EXISTS(SELECT 1 FROM public.commercial_outcome_reviews r WHERE r.outcome_id=p_outcome)
    THEN RAISE EXCEPTION 'Review packet changed or consumed' USING ERRCODE='23514'; END IF;
    -- Check every canonical item, including non-anchor registry and bytes.
    FOR item IN SELECT value FROM jsonb_array_elements(pkt.manifest->'items') LOOP
        SELECT r.id INTO valid_id FROM public.commercial_task_evidence e
          JOIN public.evidence_objects r ON r.id=e.evidence_id
          WHERE e.evidence_id=item->>'id' AND e.task_id=task.id
            AND e.owner_id=task.owner_id AND e.organization_id=task.organization_id
            AND e.evidence_type=item->>'type' AND e.content_hash=item->>'sha256'
            AND length(e.payload)=(item->>'bytes')::integer
            AND encode(sha256(e.payload),'hex')=e.content_hash
            AND r.entity_id=e.task_id AND r.captured_by=e.owner_id AND r.content_hash=e.content_hash
            AND r.evidence_type=e.evidence_type AND r.size_bytes=length(e.payload)
            AND r.storage_status='DB_STORED' FOR SHARE OF r;
        IF NOT FOUND THEN RAISE EXCEPTION 'Evidence changed' USING ERRCODE='23514'; END IF;
    END LOOP;
    INSERT INTO public.commercial_outcome_reviews
      (outcome_id,task_id,evidence_id,reviewer_id,reviewer_org_id,authority_ref,content_hash,outcome_digest,note,recorded_at)
      VALUES (p_outcome,task.id,pkt.anchor_id,actor,org,authority,pkt.anchor_hash,pkt.outcome_digest,btrim(p_note),clock_timestamp());
    UPDATE public.work_outcomes SET state='DOCUMENTED' WHERE id=p_outcome;
    RETURN 'DOCUMENTED';
END;
$$
"""

def prepare(owner):
    import httpx  # HTTP fixture only; reusable SQL has no test-client dependency.
    from .db import SessionLocal,WorkTaskRecord,WorkOutcomeRecord,CommercialJourneyScope
    from .commercial_task_evidence import load_review_manifest
    token=issue_token(Principal("commercial-native-owner","commercial-native-a",Role.PRODUCER),expires_minutes=5)
    with httpx.Client(base_url="http://127.0.0.1:8000/api/v1/",timeout=15,trust_env=False,
                      headers={"Authorization":"Bearer "+token}) as client:
        def post(path,code,body):
            r=client.post(path,json=body)
            require(r.status_code==code,"Review fixture setup failed")
            return r.json()
        j=post("journeys",201,{"message":"I have 2 kg bamboo"})["id"]
        post("journeys/"+j+"/advance",200,{"state":"INTENT_CONFIRMED","next_action":"ignored"})
        t=post("work/tasks",201,{"journey_id":j,"task_type":"SERVICE",
              "title":"Synthetic restricted review","evidence_required":["DOCUMENT","PHOTO"]})["id"]
        path="work/tasks/"+t
        for state in ("ACCEPTED","IN_PROGRESS"):
            post(path+"/state",200,{"state":state})
        ids=[]
        for kind in ("DOCUMENT","PHOTO"):
            r=client.post(path+"/evidence",params={"evidence_type":kind},
                          files={"file":("fixture.bin",kind.encode(),"application/octet-stream")})
            require(r.status_code==201,"Review fixture evidence failed")
            ids.append(r.json()["id"])
        oid=post(path+"/outcomes",201,{"outcome_type":"SERVICE","notes":"fixture claim","evidence_ids":ids})["id"]
    with owner.begin() as c:
        identity(c)
        for actor,org in (("commercial-native-reviewer","commercial-native-b"),
                          ("commercial-native-same","commercial-native-a")):
            c.execute(text("INSERT INTO public.commercial_task_review_grants "
                           "(task_id,reviewer_id,reviewer_org_id,active,authority_ref) "
                           "VALUES (:t,:u,:o,true,'synthetic review proof')"),{"t":t,"u":actor,"o":org})
    with SessionLocal() as s:
        task=s.get(WorkTaskRecord,t);outcome=s.get(WorkOutcomeRecord,oid)
        scope=s.get(CommercialJourneyScope,j)
        anchor,digest,manifest=load_review_manifest(s,task,outcome,scope)
        require(manifest is not None,"Version 2 manifest required")
        return {"outcome_id":oid,"task_id":t,"owner_id":scope.owner_id,"organization_id":scope.organization_id,
                "outcome_type":outcome.outcome_type,"notes":outcome.notes,"anchor_id":anchor.evidence_id,
                "anchor_hash":anchor.content_hash,"outcome_digest":digest,"manifest_digest":manifest.manifest_digest,
                "manifest":json.dumps(manifest.manifest),"required_types":json.dumps(task.evidence_required),
                "secondary":next(eid for eid in ids if eid!=anchor.evidence_id)}

def setup(owner,passwords,packet):
    with owner.begin() as c:
        identity(c)
        require(scalar(c,"SELECT to_regclass(:t) IS NULL AND to_regprocedure(:f) IS NULL",
            {"t":"public."+TABLE,"f":"public."+FN+"(text,text,text)"}),"Probe objects already exist")
        for role in ROLES:
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Probe login already exists")
        c.exec_driver_sql(f"""CREATE TABLE public.{TABLE} (
            outcome_id text PRIMARY KEY, task_id text NOT NULL, owner_id text NOT NULL,
            organization_id text NOT NULL, outcome_type text NOT NULL, notes text,
            anchor_id text NOT NULL, anchor_hash text NOT NULL, outcome_digest text NOT NULL,
            manifest_digest text NOT NULL, manifest jsonb NOT NULL, required_types jsonb NOT NULL)""")
        c.exec_driver_sql(f"REVOKE ALL ON public.{TABLE} FROM PUBLIC")
        c.execute(text(f"""INSERT INTO public.{TABLE} VALUES (:outcome_id,:task_id,:owner_id,:organization_id,
          :outcome_type,:notes,:anchor_id,:anchor_hash,:outcome_digest,:manifest_digest,
          CAST(:manifest AS jsonb),CAST(:required_types AS jsonb))"""),packet)
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":DEFINER})==0,"Definer already exists")
        c.exec_driver_sql(f"CREATE ROLE {DEFINER} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {DEFINER}")
        # Row-locking SELECT requires UPDATE on at least one column. These
        # residual grants are explicit, and the routine never writes them.
        grants=(
            f"SELECT ON public.{TABLE}",
            "SELECT (id,organization_id,role,active), UPDATE (name) ON public.users",
            "SELECT (id,org_type), UPDATE (name) ON public.organizations",
            "SELECT (id,journey_id,state,evidence_required), UPDATE (updated_at) ON public.work_tasks",
            "SELECT (id,stakeholder_id) ON public.journeys",
            "SELECT (journey_id,owner_id,organization_id) ON public.commercial_journey_scope",
            "SELECT (task_id,reviewer_id,reviewer_org_id,active,authority_ref), UPDATE (authority_ref) ON public.commercial_task_review_grants",
            "SELECT (id,task_id,state,outcome_type,notes,evidence_id), UPDATE (state) ON public.work_outcomes",
            "SELECT (outcome_id,task_id,manifest,manifest_digest) ON public.commercial_outcome_manifests",
            "SELECT (evidence_id,task_id,owner_id,organization_id,evidence_type,content_hash,payload) ON public.commercial_task_evidence",
            "SELECT (id,entity_id,captured_by,content_hash,evidence_type,size_bytes,storage_status), UPDATE (mime_type) ON public.evidence_objects",
            "SELECT (outcome_id), INSERT (outcome_id,task_id,evidence_id,reviewer_id,reviewer_org_id,authority_ref,content_hash,outcome_digest,note,recorded_at) ON public.commercial_outcome_reviews",
        )
        for grant in grants:
            c.exec_driver_sql(f"GRANT {grant} TO {DEFINER}")
        c.exec_driver_sql(DDL)
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION public.{FN}(text,text,text) FROM PUBLIC")
        c.exec_driver_sql(f"GRANT CREATE ON SCHEMA public TO {DEFINER}")
        c.exec_driver_sql(f"ALTER FUNCTION public.{FN}(text,text,text) OWNER TO {DEFINER}")
        c.exec_driver_sql(f"REVOKE CREATE ON SCHEMA public FROM {DEFINER}")
        for role,password in passwords.items():
            c.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.exec_driver_sql(f"GRANT CONNECT ON DATABASE aranya_lab TO {role}")
            c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
            c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION public.{FN}(text,text,text) TO {role}")

def cleanup(owner):
    with owner.begin() as c:
        identity(c)
        c.exec_driver_sql(f"DROP FUNCTION public.{FN}(text,text,text)")
        c.exec_driver_sql(f"DROP TABLE public.{TABLE}")
        c.exec_driver_sql(f"DROP OWNED BY {DEFINER}")
        c.exec_driver_sql(f"DROP ROLE {DEFINER}")
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":DEFINER})==0,"Definer cleanup failed")
        for role in ROLES:
            c.exec_driver_sql(f"DROP OWNED BY {role}")
            c.exec_driver_sql(f"DROP ROLE {role}")
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Role cleanup failed")

def denied(c,params,code):
    sp=c.begin_nested()
    try:
        c.execute(CALL,params)
    except DBAPIError as exc:
        sp.rollback()
        require(getattr(exc.orig,"sqlstate",None)==code,"Unexpected review rejection")
    else:
        sp.rollback()
        raise RuntimeError("Forbidden review succeeded")

def inspect_definer(owner):
    checks=0
    with owner.begin() as c:
        identity(c)
        def check(ok):
            nonlocal checks
            require(ok,"Review execution role assurance failed")
            checks+=1
        check(scalar(c,"SELECT NOT (rolcanlogin OR rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication OR rolinherit) FROM pg_roles WHERE rolname=:r",{"r":DEFINER}))
        check(scalar(c,"SELECT count(*) FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=:r) OR roleid=(SELECT oid FROM pg_roles WHERE rolname=:r)",{"r":DEFINER})==0)
        check(scalar(c,"SELECT count(*) FROM pg_class WHERE relowner=(SELECT oid FROM pg_roles WHERE rolname=:r)",{"r":DEFINER})==0)
        check(not scalar(c,"SELECT has_schema_privilege(:r,'public','CREATE') OR has_database_privilege(:r,current_database(),'CREATE')",{"r":DEFINER}))
        check(scalar(c,"SELECT count(*) FROM pg_proc WHERE proowner=(SELECT oid FROM pg_roles WHERE rolname=:r)",{"r":DEFINER})==1)
        check(scalar(c,"SELECT p.prosecdef AND p.proowner=(SELECT oid FROM pg_roles WHERE rolname=:r) AND p.proconfig=ARRAY['search_path=pg_catalog'] FROM pg_proc p WHERE p.oid=to_regprocedure(:f)",{"r":DEFINER,"f":"public."+FN+"(text,text,text)"}))
        check(not scalar(c,"SELECT EXISTS (SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=to_regprocedure(:f) AND a.grantee=0 AND a.privilege_type='EXECUTE')",{"f":"public."+FN+"(text,text,text)"}))
        c.exec_driver_sql(f"SET LOCAL ROLE {DEFINER}")
        try:
            for stmt in (
                f"UPDATE public.{TABLE} SET outcome_digest='forged' WHERE false",
                "UPDATE public.users SET active=false WHERE false",
                "UPDATE public.users SET role='ADMIN' WHERE false",
                "UPDATE public.organizations SET org_type='COMMERCIAL' WHERE false",
                "UPDATE public.commercial_task_review_grants SET active=true WHERE false",
                "UPDATE public.work_tasks SET state='COMPLETED' WHERE false",
                "UPDATE public.work_outcomes SET notes='forged' WHERE false",
                "UPDATE public.evidence_objects SET content_hash='forged' WHERE false",
                "UPDATE public.commercial_task_evidence SET payload=payload WHERE false",
                "UPDATE public.commercial_outcome_reviews SET note='forged' WHERE false",
                "DELETE FROM public.commercial_outcome_reviews WHERE false",
                "TRUNCATE public.commercial_outcome_reviews",
                "SELECT * FROM public.forest_units",
                "SELECT * FROM public.settlements",
                "CREATE TABLE public.aranya_review_definer_forbidden(id integer)",
            ):
                expect_sqlstate(c,stmt,"42501");checks+=1
        finally:
            c.exec_driver_sql("RESET ROLE")
    return checks

def run(owner):
    packet=prepare(owner)
    params={"outcome":packet["outcome_id"],"digest":packet["outcome_digest"],"note":"Synthetic documentary review"}
    passwords={r:token_hex(32) for r in ROLES}
    setup(owner,passwords,packet)
    engines={}
    checks=0
    try:
        definer_checks=inspect_definer(owner)
        for role in ROLES:
            engines[role]=create_engine(owner.url.set(username=role,password=passwords[role]),
                                        poolclass=NullPool,hide_parameters=True)
            with engines[role].begin() as c:
                check_runtime_role(c)
                require(tuple(c.execute(text("SELECT current_database(),session_user,current_user")).one())==
                        ("aranya_lab",role,role),"Not direct reviewer writer login")
                checks+=2
                for sql in (f"SELECT * FROM public.{TABLE}",f"DELETE FROM public.{TABLE} WHERE false",
                    "UPDATE public.work_outcomes SET state='DOCUMENTED' WHERE false",
                    "INSERT INTO public.commercial_outcome_reviews SELECT * FROM public.commercial_outcome_reviews WHERE false",
                    "UPDATE public.commercial_task_review_grants SET active=true WHERE false",
                    "SELECT * FROM public.commercial_task_evidence","SELECT * FROM public.forest_units",
                    "SELECT * FROM public.settlements","SET ROLE aranya_lab","SET ROLE "+DEFINER,
                    "SET ROLE "+(SAME if role==REVIEWER else REVIEWER)):
                    expect_sqlstate(c,sql,"42501");checks+=1
                denied(c,{**params,"outcome":"unassembled"}, "42501");checks+=1
                if role==SAME:
                    denied(c,params,"42501");checks+=1
                else:
                    denied(c,{**params,"digest":"0"*64},"23514");checks+=1
                    denied(c,{**params,"note":" "},"23514");checks+=1
        from .commercial_epoch_writer_probe import qualify as qualify_epoch
        committed_packet=prepare(owner)
        application_packet=prepare(owner)
        with owner.begin() as c:
            identity(c)
            c.execute(text(f"""INSERT INTO public.{TABLE} VALUES (:outcome_id,:task_id,:owner_id,:organization_id,
              :outcome_type,:notes,:anchor_id,:anchor_hash,:outcome_digest,:manifest_digest,
              CAST(:manifest AS jsonb),CAST(:required_types AS jsonb))"""),[committed_packet,application_packet])
        epoch_checks=qualify_epoch(owner,engines[REVIEWER],ddl=DDL,fn=FN,definer=DEFINER,
            role=REVIEWER,actor="commercial-native-reviewer",signature="p_outcome text,p_digest text,p_note text",
            mutation="    INSERT INTO public.commercial_outcome_reviews",args=":outcome,:digest,:note",params=params,expected="DOCUMENTED",
            commit_params={"outcome":committed_packet["outcome_id"],"digest":committed_packet["outcome_digest"],"note":"Synthetic committed HTTP review"},
            application_params={"outcome":application_packet["outcome_id"],"task":application_packet["task_id"],"digest":application_packet["outcome_digest"],"note":"Synthetic application review"})
        # Revocation and non-anchor registry substitution must invalidate a
        # previously assembled packet. Restore fixture state in finally.
        mutations=(
            ("UPDATE public.commercial_task_review_grants SET active=:v WHERE task_id=:id AND reviewer_id='commercial-native-reviewer'",
             packet["task_id"],False,True,"42501"),
            ("UPDATE public.users SET active=:v WHERE id=:id",
             "commercial-native-reviewer",False,True,"42501"),
        )
        for sql,key,bad,good,code in mutations:
            with owner.begin() as c:
                require(c.execute(text(sql),{"v":bad,"id":key}).rowcount==1,"Fixture mutation failed")
            try:
                with engines[REVIEWER].begin() as c:
                    denied(c,params,code);checks+=1
            finally:
                with owner.begin() as c:
                    require(c.execute(text(sql),{"v":good,"id":key}).rowcount==1,"Fixture restore failed")
        with owner.begin() as c:
            original=scalar(c,"SELECT content_hash FROM public.evidence_objects WHERE id=:id",{"id":packet["secondary"]})
            c.execute(text("UPDATE public.evidence_objects SET content_hash=:v WHERE id=:id"),{"v":"0"*64,"id":packet["secondary"]})
        try:
            with engines[REVIEWER].begin() as c:
                denied(c,params,"23514");checks+=1
        finally:
            with owner.begin() as c:
                c.execute(text("UPDATE public.evidence_objects SET content_hash=:v WHERE id=:id"),{"v":original,"id":packet["secondary"]})
        with engines[REVIEWER].connect() as c:
            tx=c.begin()
            try:
                require(c.execute(CALL,params).scalar_one()=="DOCUMENTED","Review execution failed")
                checks+=1
            finally:
                tx.rollback()
        with owner.connect() as c:
            require(scalar(c,"SELECT count(*) FROM public.commercial_outcome_reviews WHERE outcome_id=:id",{"id":params["outcome"]})==0,"Rollback leaked receipt")
            require(scalar(c,"SELECT state FROM public.work_outcomes WHERE id=:id",{"id":params["outcome"]})=="CLAIMED","Rollback leaked outcome")
            checks+=2
        barrier=Barrier(2,timeout=5)
        def submit():
            try:
                with engines[REVIEWER].begin() as c:
                    c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
                    barrier.wait()
                    require(c.execute(CALL,params).scalar_one()=="DOCUMENTED","Review result mismatch")
                return "committed"
            except DBAPIError as exc:
                return getattr(exc.orig,"sqlstate",None)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(submit) for _ in range(2)]
            results=[f.result(timeout=25) for f in futures]
        require(sorted(results)==["23514","committed"],"Concurrent review did not commit exactly once")
        checks+=2
        with owner.connect() as c:
            require(scalar(c,"SELECT count(*) FROM public.commercial_outcome_reviews WHERE outcome_id=:id AND outcome_digest=:d AND reviewer_id='commercial-native-reviewer'",{"id":params["outcome"],"d":params["digest"]})==1,"Exact receipt missing")
            require(scalar(c,"SELECT state FROM public.work_outcomes WHERE id=:id",{"id":params["outcome"]})=="DOCUMENTED","Outcome not documented")
            require(scalar(c,"SELECT state FROM public.work_tasks WHERE id=:id",{"id":packet["task_id"]})=="EVIDENCE_PENDING","Review exceeded authority")
            require(scalar(c,"SELECT count(*) FROM public.settlements WHERE task_id=:id",{"id":packet["task_id"]})==0,"Unexpected payable record")
            checks+=4
        return {"epoch_bound_write_checks":epoch_checks,"restricted_review_write_checks":checks,"direct_reviewer_writer_logins":2,
                "concurrent_receipt_results":sorted(results),"trusted_owner_packet_assembly":True,
                "owner_side_definer":False,"dedicated_nologin_definer":True,"definer_catalog_and_denial_checks":definer_checks,"review_api_mediated":False,"production_authorized":False}
    finally:
        for engine in engines.values(): engine.dispose()
        cleanup(owner)

def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and engine.dialect.name=="postgresql","Disposable native lab required")
    check_database(engine,managed=True)
    try:
        result=run(engine)
    except Exception:
        raise RuntimeError("Restricted documentary review mediation qualification failed") from None
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    main()
