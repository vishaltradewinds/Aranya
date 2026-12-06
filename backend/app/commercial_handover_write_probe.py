"""Disposable restricted handover acknowledgement proof using existing packets.

No new schema or packet store. The original API is the trusted canonical packet
assembler; the restricted SQL path reconstructs the stored packet's semantics.
The lab routine is not installed in production and is not an API adapter.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from secrets import token_hex
import json
import httpx
from sqlalchemy import create_engine,text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from .auth import Principal,Role,issue_token
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role
from .commercial_task_evidence import canonical_digest

RECIPIENT="aranya_probe_handover_recipient"
FOREIGN="aranya_probe_handover_foreign"
ROLES=(RECIPIENT,FOREIGN)
DEFINER="aranya_probe_handover_definer"
FN="aranya_probe_handover_ack"
CALL=text(f"SELECT public.{FN}(:handover,:digest,:note)")
DDL=f"""
CREATE FUNCTION public.{FN}(p_handover text,p_digest text,p_note text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE
    actor text;
    org text;
    binding record;
    task record;
    h record;
    p record;
    item jsonb;
    rebuilt_item jsonb;
    rebuilt_items jsonb := '[]'::jsonb;
    required_types jsonb;
    rebuilt_manifest jsonb;
    rebuilt_packet jsonb;
    prior_id text := '';
    locked_count integer;
    accepted_time timestamptz;
BEGIN
    CASE session_user
      WHEN '{RECIPIENT}' THEN actor:='commercial-native-receiver'; org:='commercial-native-a';
      WHEN '{FOREIGN}' THEN actor:='commercial-native-foreign'; org:='commercial-native-b';
      ELSE RAISE EXCEPTION 'Handover authority required' USING ERRCODE='42501';
    END CASE;
    SELECT handover_id,task_id,journey_id,organization_id,sender_id,recipient_id INTO binding
      FROM public.commercial_handover_scope WHERE handover_id=p_handover
        AND recipient_id=actor AND organization_id=org AND sender_id<>actor;
    IF NOT FOUND THEN RAISE EXCEPTION 'Handover authority required' USING ERRCODE='42501'; END IF;
    -- Both current actors must be producers for this deliberately bounded lab profile.
    PERFORM 1 FROM public.users u JOIN public.organizations o ON o.id=u.organization_id
      WHERE u.id IN (actor,binding.sender_id) AND u.organization_id=org
        AND u.active AND u.role='PRODUCER' AND o.org_type<>'FOREST_DEPARTMENT'
      ORDER BY u.id FOR SHARE OF u,o;
    GET DIAGNOSTICS locked_count = ROW_COUNT;
    IF locked_count<>2 THEN RAISE EXCEPTION 'Handover authority required' USING ERRCODE='42501'; END IF;
    SELECT t.id,t.journey_id,t.state,t.evidence_required INTO task
      FROM public.work_tasks t JOIN public.journeys j ON j.id=t.journey_id
      JOIN public.commercial_journey_scope s ON s.journey_id=j.id AND s.owner_id=j.stakeholder_id
      WHERE t.id=binding.task_id AND t.journey_id=binding.journey_id
        AND s.owner_id=binding.sender_id AND s.organization_id=org FOR UPDATE OF t;
    IF NOT FOUND THEN RAISE EXCEPTION 'Handover authority required' USING ERRCODE='42501'; END IF;
    SELECT id,task_id,from_party,to_party,quantity,unit,evidence_id,state,accepted_by,accepted_at,notes INTO h
      FROM public.handovers WHERE id=p_handover AND task_id=task.id
      AND from_party=binding.sender_id AND to_party=actor FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Handover authority required' USING ERRCODE='42501'; END IF;
    SELECT packet::jsonb AS packet,packet_digest INTO p
      FROM public.commercial_handover_packets WHERE handover_id=h.id;
    IF NOT FOUND THEN RAISE EXCEPTION 'Exact packet required' USING ERRCODE='23514'; END IF;
    IF task.state<>'HANDOVER_PENDING' OR h.state<>'PENDING_ACCEPTANCE'
       OR h.accepted_by IS NOT NULL OR h.accepted_at IS NOT NULL
       OR p_digest IS DISTINCT FROM p.packet_digest
       OR p_digest IS NULL OR p_digest !~ '^[0-9a-f]{{64}}$'
       OR (p_note IS NOT NULL AND length(p_note)>1000)
       OR EXISTS(SELECT 1 FROM public.commercial_handover_acknowledgements a WHERE a.handover_id=h.id)
       OR jsonb_typeof(p.packet->'evidence'->'items') IS DISTINCT FROM 'array'
    THEN RAISE EXCEPTION 'Handover packet changed or consumed' USING ERRCODE='23514'; END IF;
    IF jsonb_array_length(p.packet->'evidence'->'items') NOT BETWEEN 1 AND 8
       OR jsonb_typeof(task.evidence_required::jsonb) IS DISTINCT FROM 'array'
    THEN RAISE EXCEPTION 'Handover evidence invalid' USING ERRCODE='23514'; END IF;
    SELECT COALESCE(jsonb_agg(to_jsonb(v) ORDER BY v COLLATE "C"),'[]'::jsonb)
      INTO required_types FROM (SELECT DISTINCT value AS v
        FROM jsonb_array_elements_text(task.evidence_required::jsonb)) q;
    FOR item IN SELECT value FROM jsonb_array_elements(p.packet->'evidence'->'items') LOOP
        IF item->>'id' IS NULL OR (item->>'id') COLLATE "C" <= prior_id COLLATE "C"
        THEN RAISE EXCEPTION 'Invalid evidence order' USING ERRCODE='23514'; END IF;
        prior_id:=item->>'id';
        SELECT jsonb_build_object('id',e.evidence_id,'type',e.evidence_type,
                  'sha256',e.content_hash,'bytes',length(e.payload)) INTO rebuilt_item
          FROM public.commercial_task_evidence e JOIN public.evidence_objects r ON r.id=e.evidence_id
          WHERE e.evidence_id=prior_id AND e.task_id=task.id AND e.owner_id=binding.sender_id
            AND e.organization_id=org AND encode(sha256(e.payload),'hex')=e.content_hash
            AND r.entity_id=e.task_id AND r.captured_by=e.owner_id AND r.content_hash=e.content_hash
            AND r.evidence_type=e.evidence_type AND r.size_bytes=length(e.payload)
            AND r.storage_status='DB_STORED' FOR SHARE OF r;
        IF NOT FOUND OR rebuilt_item IS DISTINCT FROM item
        THEN RAISE EXCEPTION 'Handover evidence changed' USING ERRCODE='23514'; END IF;
        rebuilt_items:=rebuilt_items || jsonb_build_array(rebuilt_item);
    END LOOP;
    IF h.evidence_id IS DISTINCT FROM rebuilt_items->0->>'id'
      OR EXISTS(SELECT 1 FROM jsonb_array_elements_text(required_types) req(kind)
          WHERE NOT EXISTS(SELECT 1 FROM jsonb_array_elements(rebuilt_items) e(value)
            WHERE e.value->>'type'=req.kind))
    THEN RAISE EXCEPTION 'Evidence requirements not met' USING ERRCODE='23514'; END IF;
    rebuilt_manifest:=jsonb_build_object('version',2,'task_id',task.id,'organization_id',org,
      'owner_id',binding.sender_id,'required_types',required_types,'items',rebuilt_items);
    rebuilt_packet:=jsonb_build_object('version',1,'handover_id',h.id,'task_id',task.id,
      'journey_id',task.journey_id,'organization_id',org,'sender_id',binding.sender_id,
      'recipient_id',actor,'quantity',h.quantity,'unit',h.unit,'notes',h.notes,'evidence',rebuilt_manifest);
    IF rebuilt_packet IS DISTINCT FROM p.packet
    THEN RAISE EXCEPTION 'Handover terms changed' USING ERRCODE='23514'; END IF;
    accepted_time:=clock_timestamp();
    INSERT INTO public.commercial_handover_acknowledgements
      (handover_id,recipient_id,packet_digest,note,recorded_at)
      VALUES (h.id,actor,p.packet_digest,p_note,accepted_time);
    UPDATE public.handovers SET state='ACCEPTED',accepted_by=actor,accepted_at=accepted_time WHERE id=h.id;
    UPDATE public.work_tasks SET state='EVIDENCE_PENDING',updated_at=accepted_time WHERE id=task.id;
    RETURN 'ACCEPTED';
END;
$$
"""

def prepare(owner):
    token=issue_token(Principal("commercial-native-owner","commercial-native-a",Role.PRODUCER),expires_minutes=5)
    with httpx.Client(base_url="http://127.0.0.1:8000/api/v1/",timeout=15,trust_env=False,
                      headers={"Authorization":"Bearer "+token}) as c:
        def post(path,code,body):
            r=c.post(path,json=body)
            require(r.status_code==code,"Handover fixture setup failed")
            return r.json()
        j=post("journeys",201,{"message":"I have 2 kg bamboo"})["id"]
        post("journeys/"+j+"/advance",200,{"state":"INTENT_CONFIRMED","next_action":"ignored"})
        t=post("work/tasks",201,{"journey_id":j,"task_type":"SERVICE",
             "title":"Synthetic restricted handover","evidence_required":["PHOTO","DOCUMENT"]})["id"]
        path="work/tasks/"+t
        for state in ("ACCEPTED","IN_PROGRESS"):
            post(path+"/state",200,{"state":state})
        ids=[]
        for kind in ("PHOTO","DOCUMENT"):
            r=c.post(path+"/evidence",params={"evidence_type":kind},
                     files={"file":("fixture.bin",kind.encode(),"application/octet-stream")})
            require(r.status_code==201,"Handover evidence fixture failed")
            ids.append(r.json()["id"])
        result=post("transactions/tasks/"+t+"/handover",201,{"to_party":"commercial-native-receiver",
             "evidence_ids":ids,"quantity":2,"unit":"kg","notes":"original terms"})
    with owner.connect() as c:
        identity(c)
        row=c.execute(text("SELECT packet,packet_digest FROM public.commercial_handover_packets WHERE handover_id=:h"),{"h":result["id"]}).one()
        require(canonical_digest(row.packet)==row.packet_digest==result["packet_digest"],"Canonical packet digest mismatch")
    return {"id":result["id"],"task":t,"digest":result["packet_digest"],"secondary":sorted(ids)[1]}

def setup(owner,passwords):
    with owner.begin() as c:
        identity(c)
        require(scalar(c,"SELECT to_regprocedure(:f) IS NULL",{"f":"public."+FN+"(text,text,text)"}),"Function already exists")
        for role in (*ROLES,DEFINER):
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Role already exists")
        c.exec_driver_sql(f"CREATE ROLE {DEFINER} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {DEFINER}")
        for grant in (
            "SELECT (id,organization_id,active,role), UPDATE (name) ON public.users",
            "SELECT (id,org_type), UPDATE (name) ON public.organizations",
            "SELECT (handover_id,task_id,journey_id,organization_id,sender_id,recipient_id) ON public.commercial_handover_scope",
            "SELECT (id,journey_id,state,evidence_required), UPDATE (state,updated_at) ON public.work_tasks",
            "SELECT (id,stakeholder_id) ON public.journeys",
            "SELECT (journey_id,owner_id,organization_id) ON public.commercial_journey_scope",
            "SELECT (id,task_id,from_party,to_party,quantity,unit,evidence_id,state,accepted_by,accepted_at,notes), UPDATE (state,accepted_by,accepted_at) ON public.handovers",
            "SELECT (handover_id,packet,packet_digest) ON public.commercial_handover_packets",
            "SELECT (evidence_id,task_id,owner_id,organization_id,evidence_type,content_hash,payload) ON public.commercial_task_evidence",
            "SELECT (id,entity_id,captured_by,content_hash,evidence_type,size_bytes,storage_status), UPDATE (mime_type) ON public.evidence_objects",
            "SELECT (handover_id), INSERT (handover_id,recipient_id,packet_digest,note,recorded_at) ON public.commercial_handover_acknowledgements",
        ):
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
        for role in (*ROLES,DEFINER):
            c.exec_driver_sql(f"DROP OWNED BY {role}")
            c.exec_driver_sql(f"DROP ROLE {role}")
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Role cleanup failed")

def denied(c,params,code):
    sp=c.begin_nested()
    try:
        c.execute(CALL,params)
    except DBAPIError as exc:
        sp.rollback()
        require(getattr(exc.orig,"sqlstate",None)==code,"Unexpected handover rejection")
    else:
        sp.rollback()
        raise RuntimeError("Forbidden handover succeeded")

def inspect_definer(owner):
    checks=0
    with owner.begin() as c:
        identity(c)
        def check(ok):
            nonlocal checks
            require(ok,"Handover definer assurance failed")
            checks+=1
        check(scalar(c,"SELECT NOT (rolcanlogin OR rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication OR rolinherit) FROM pg_roles WHERE rolname=:r",{"r":DEFINER}))
        check(scalar(c,"SELECT count(*) FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=:r) OR roleid=(SELECT oid FROM pg_roles WHERE rolname=:r)",{"r":DEFINER})==0)
        check(scalar(c,"SELECT count(*) FROM pg_class WHERE relowner=(SELECT oid FROM pg_roles WHERE rolname=:r)",{"r":DEFINER})==0)
        check(not scalar(c,"SELECT has_schema_privilege(:r,'public','CREATE') OR has_database_privilege(:r,current_database(),'CREATE')",{"r":DEFINER}))
        check(scalar(c,"SELECT p.prosecdef AND p.proowner=(SELECT oid FROM pg_roles WHERE rolname=:r) AND p.proconfig=ARRAY['search_path=pg_catalog'] FROM pg_proc p WHERE p.oid=to_regprocedure(:f)",{"r":DEFINER,"f":"public."+FN+"(text,text,text)"}))
        check(not scalar(c,"SELECT EXISTS (SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid=to_regprocedure(:f) AND a.grantee=0 AND a.privilege_type='EXECUTE')",{"f":"public."+FN+"(text,text,text)"}))
        c.exec_driver_sql(f"SET LOCAL ROLE {DEFINER}")
        try:
            for stmt in (
                "UPDATE public.users SET active=false WHERE false",
                "UPDATE public.organizations SET org_type='COMMERCIAL' WHERE false",
                "UPDATE public.handovers SET quantity=3 WHERE false",
                "UPDATE public.handovers SET notes='forged' WHERE false",
                "UPDATE public.commercial_handover_scope SET recipient_id='forged' WHERE false",
                "UPDATE public.commercial_handover_packets SET packet_digest='forged' WHERE false",
                "UPDATE public.commercial_handover_acknowledgements SET note='forged' WHERE false",
                "DELETE FROM public.commercial_handover_acknowledgements WHERE false",
                "UPDATE public.evidence_objects SET content_hash='forged' WHERE false",
                "UPDATE public.work_tasks SET assigned_to='forged' WHERE false",
                "SELECT * FROM public.forest_units",
                "SELECT * FROM public.settlements",
            ):
                expect_sqlstate(c,stmt,"42501");checks+=1
        finally:
            c.exec_driver_sql("RESET ROLE")
    return checks

def run(owner):
    packet=prepare(owner)
    params={"handover":packet["id"],"digest":packet["digest"],"note":"received"}
    passwords={r:token_hex(32) for r in ROLES}
    setup(owner,passwords)
    engines={}
    checks=0
    try:
        definer_checks=inspect_definer(owner)
        for role in ROLES:
            engines[role]=create_engine(owner.url.set(username=role,password=passwords[role]),poolclass=NullPool,hide_parameters=True)
            with engines[role].begin() as c:
                check_runtime_role(c)
                require(tuple(c.execute(text("SELECT current_database(),session_user,current_user")).one())==("aranya_lab",role,role),"Not direct handover login")
                checks+=2
                for stmt in (
                    "SELECT * FROM public.handovers","UPDATE public.handovers SET state='ACCEPTED' WHERE false",
                    "INSERT INTO public.commercial_handover_acknowledgements SELECT * FROM public.commercial_handover_acknowledgements WHERE false",
                    "SELECT * FROM public.commercial_task_evidence","SELECT * FROM public.forest_units",
                    "SELECT * FROM public.settlements","SET ROLE aranya_lab","SET ROLE "+DEFINER,
                ):
                    expect_sqlstate(c,stmt,"42501");checks+=1
                denied(c,{**params,"handover":"missing"},"42501");checks+=1
                if role==FOREIGN:
                    denied(c,params,"42501");checks+=1
                else:
                    denied(c,{**params,"digest":"0"*64},"23514");checks+=1
                    denied(c,{**params,"digest":None},"23514");checks+=1
                    denied(c,{**params,"note":"x"*1001},"23514");checks+=1
        from .commercial_epoch_writer_probe import qualify as qualify_epoch
        committed_packet=prepare(owner)
        application_packet=prepare(owner)
        epoch_checks=qualify_epoch(owner,engines[RECIPIENT],ddl=DDL,fn=FN,definer=DEFINER,
            role=RECIPIENT,actor="commercial-native-receiver",signature="p_handover text,p_digest text,p_note text",
            mutation="    INSERT INTO public.commercial_handover_acknowledgements",args=":handover,:digest,:note",params=params,expected="ACCEPTED",
            commit_params={"handover":committed_packet["id"],"digest":committed_packet["digest"],"note":"Synthetic committed HTTP acknowledgement"},
            application_params={"handover":application_packet["id"],"digest":application_packet["digest"],"note":"Synthetic application acknowledgement"})
        mutations=(
            ("UPDATE public.users SET active=:v WHERE id=:id","commercial-native-owner",False,True,"42501"),
            ("UPDATE public.users SET active=:v WHERE id=:id","commercial-native-receiver",False,True,"42501"),
            ("UPDATE public.handovers SET quantity=:v WHERE id=:id",packet["id"],3,2,"23514"),
        )
        for stmt,key,bad,good,code in mutations:
            with owner.begin() as c:
                identity(c)
                require(c.execute(text(stmt),{"v":bad,"id":key}).rowcount==1,"Fixture mutation failed")
            try:
                with engines[RECIPIENT].begin() as c:
                    denied(c,params,code);checks+=1
            finally:
                with owner.begin() as c:
                    identity(c)
                    require(c.execute(text(stmt),{"v":good,"id":key}).rowcount==1,"Fixture restore failed")
        with owner.begin() as c:
            identity(c)
            original=scalar(c,"SELECT content_hash FROM public.evidence_objects WHERE id=:id",{"id":packet["secondary"]})
            c.execute(text("UPDATE public.evidence_objects SET content_hash=:v WHERE id=:id"),{"v":"0"*64,"id":packet["secondary"]})
        try:
            with engines[RECIPIENT].begin() as c:
                denied(c,params,"23514");checks+=1
        finally:
            with owner.begin() as c:
                identity(c)
                c.execute(text("UPDATE public.evidence_objects SET content_hash=:v WHERE id=:id"),{"v":original,"id":packet["secondary"]})
        with engines[RECIPIENT].connect() as c:
            tx=c.begin()
            try:
                require(c.execute(CALL,params).scalar_one()=="ACCEPTED","Exact acknowledgement failed")
                checks+=1
            finally:
                tx.rollback()
        with owner.connect() as c:
            identity(c)
            require(scalar(c,"SELECT state FROM public.handovers WHERE id=:id",{"id":packet["id"]})=="PENDING_ACCEPTANCE","Rollback leaked acceptance")
            require(scalar(c,"SELECT count(*) FROM public.commercial_handover_acknowledgements WHERE handover_id=:id",{"id":packet["id"]})==0,"Rollback leaked receipt")
            checks+=2
        barrier=Barrier(2,timeout=5)
        def submit():
            try:
                with engines[RECIPIENT].begin() as c:
                    c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
                    barrier.wait()
                    require(c.execute(CALL,params).scalar_one()=="ACCEPTED","Acknowledgement mismatch")
                return "committed"
            except DBAPIError as exc:
                return getattr(exc.orig,"sqlstate",None)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(submit) for _ in range(2)]
            results=[f.result(timeout=25) for f in futures]
        require(sorted(results)==["23514","committed"],"Concurrent receipt did not commit exactly once")
        checks+=2
        with owner.connect() as c:
            identity(c)
            require(scalar(c,"SELECT count(*) FROM public.commercial_handover_acknowledgements WHERE handover_id=:id AND packet_digest=:d AND recipient_id='commercial-native-receiver'",{"id":packet["id"],"d":packet["digest"]})==1,"Receipt mismatch")
            require(scalar(c,"SELECT state FROM public.work_tasks WHERE id=:id",{"id":packet["task"]})=="EVIDENCE_PENDING","Task exceeded authority")
            require(scalar(c,"SELECT notes FROM public.handovers WHERE id=:id",{"id":packet["id"]})=="original terms","Original terms changed")
            require(scalar(c,"SELECT count(*) FROM public.settlements WHERE task_id=:id",{"id":packet["task"]})==0,"Unexpected settlement")
            checks+=4
        return {"epoch_bound_write_checks":epoch_checks,"restricted_handover_write_checks":checks,"definer_catalog_and_denial_checks":definer_checks,
                "direct_recipient_logins":2,"concurrent_receipt_results":sorted(results),
                "trusted_canonical_packet_assembly":True,"handover_api_mediated":False,"production_authorized":False}
    finally:
        for engine in engines.values(): engine.dispose()
        cleanup(owner)

def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and engine.dialect.name=="postgresql","Disposable native lab required")
    check_database(engine,managed=True)
    result=run(engine)
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    main()
