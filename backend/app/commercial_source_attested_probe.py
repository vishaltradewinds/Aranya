"""Separate attestation and receipt execution on a disposable measured event.

Attester is trusted to run Python verification. Writer cannot supply arbitrary
result fields or insert an attestation. The owner-controlled lock/context and
write routines are lab-only; privileged owner and attester compromise remain
out of scope. No permanent enrollment or independent physical certification.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from secrets import token_hex
import json
from sqlalchemy import create_engine,text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from .commercial_source_event_probe import POLICY,EVENT,prepare_fixture,setup,state
from .commercial_source_authority_probe import RELY,ADMIN,SCHEMA,FN,roles
from .commercial_measurement_source import evaluate_signed_mass
from .commercial_verifier_snapshot import snapshot
from .commercial_verify_worker import digest
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role

WRITER="aranya_probe_source_receipt_writer"
ATTEST="public.aranya_probe_source_attestation"
CONTEXT="public.aranya_probe_source_attested_context"
WRITE="public.aranya_probe_record_source_attestation"
CALL=text(f"SELECT {WRITE}(:event,:assessment)")

def install(owner,passwords):
    roles(owner,passwords)
    with owner.begin() as c:
        identity(c)
        c.exec_driver_sql(f"REVOKE UPDATE (proof,assessment_digest,recorded_at) ON {EVENT} FROM {RELY}")
        c.exec_driver_sql(f"REVOKE EXECUTE ON FUNCTION {FN}(text) FROM {RELY}")
        c.exec_driver_sql(f"""CREATE TABLE {ATTEST} (
          event_id text PRIMARY KEY REFERENCES {EVENT}(event_id),
          context_digest text NOT NULL CHECK(length(context_digest)=64),
          proof jsonb NOT NULL, assessment_digest text NOT NULL CHECK(length(assessment_digest)=64))""")
        c.exec_driver_sql(f"REVOKE ALL ON {ATTEST} FROM PUBLIC")
        c.exec_driver_sql(f"GRANT INSERT ON {ATTEST} TO {RELY}")
        # Capture the same locked business context at attestation and receipt
        # time. SQL fingerprint is local PostgreSQL JSONB serialization, not
        # a replacement for the existing portable canonical snapshot digest.
        c.exec_driver_sql(f"""CREATE FUNCTION {CONTEXT}(p_event text) RETURNS text
          LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
          DECLARE e record; p record; ctx jsonb;
          BEGIN
            IF session_user NOT IN ('{RELY}','{WRITER}') THEN
              RAISE EXCEPTION 'Source authority required' USING ERRCODE='42501'; END IF;
            SELECT * INTO e FROM {EVENT} WHERE event_id=p_event FOR UPDATE;
            IF NOT FOUND THEN RAISE EXCEPTION 'Event unavailable' USING ERRCODE='42501'; END IF;
            IF e.recorded_at IS NOT NULL THEN RAISE EXCEPTION 'Event consumed' USING ERRCODE='23514'; END IF;
            SELECT * INTO p FROM {POLICY} WHERE key_id=e.key_id FOR SHARE;
            IF NOT FOUND OR p.revoked OR p.policy_digest IS DISTINCT FROM e.policy_digest THEN
              RAISE EXCEPTION 'Source policy unavailable' USING ERRCODE='42501'; END IF;
            PERFORM 1 FROM public.work_tasks t JOIN public.handovers h ON h.task_id=t.id
              WHERE h.id=e.handover_id FOR UPDATE OF t,h;
            IF NOT FOUND THEN RAISE EXCEPTION 'Source context unavailable' USING ERRCODE='42501'; END IF;
            PERFORM 1 FROM public.journeys j JOIN public.work_tasks t ON t.journey_id=j.id
              JOIN public.handovers h ON h.task_id=t.id WHERE h.id=e.handover_id FOR SHARE OF j;
            IF NOT FOUND THEN RAISE EXCEPTION 'Journey unavailable' USING ERRCODE='42501'; END IF;
            PERFORM 1 FROM public.evidence_objects WHERE id=e.evidence_id FOR SHARE;
            IF NOT FOUND THEN RAISE EXCEPTION 'Source evidence unavailable' USING ERRCODE='42501'; END IF;
            SELECT jsonb_build_array(to_jsonb(e),to_jsonb(p),to_jsonb(t),to_jsonb(h),to_jsonb(j),
              to_jsonb(s),to_jsonb(js),to_jsonb(hp),to_jsonb(a),to_jsonb(v),to_jsonb(r))
              INTO ctx FROM public.handovers h JOIN public.work_tasks t ON t.id=h.task_id
              JOIN public.journeys j ON j.id=t.journey_id
              JOIN public.commercial_handover_scope s ON s.handover_id=h.id
              JOIN public.commercial_journey_scope js ON js.journey_id=j.id
              JOIN public.commercial_handover_packets hp ON hp.handover_id=h.id
              JOIN public.commercial_handover_acknowledgements a ON a.handover_id=h.id
              JOIN public.commercial_task_evidence v ON v.task_id=t.id AND v.evidence_id=e.evidence_id
              JOIN public.evidence_objects r ON r.id=v.evidence_id
              WHERE h.id=e.handover_id AND v.content_hash=e.measurement_hash
                AND r.content_hash=v.content_hash AND encode(sha256(v.payload),'hex')=v.content_hash
                AND t.state='EVIDENCE_PENDING' AND h.state='ACCEPTED';
            IF NOT FOUND THEN RAISE EXCEPTION 'Source context changed' USING ERRCODE='23514'; END IF;
            RETURN encode(sha256(convert_to(ctx::text,'UTF8')),'hex');
          END $$""")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {CONTEXT}(text) FROM PUBLIC")
        c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {CONTEXT}(text) TO {RELY},{WRITER}")
        c.exec_driver_sql(f"""CREATE FUNCTION {WRITE}(p_event text,p_assessment text) RETURNS text
          LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
          DECLARE ctx text; a record;
          BEGIN
            IF session_user<>'{WRITER}' THEN RAISE EXCEPTION 'Receipt writer required' USING ERRCODE='42501'; END IF;
            ctx:={CONTEXT}(p_event);
            SELECT * INTO a FROM {ATTEST} WHERE event_id=p_event;
            IF NOT FOUND OR a.context_digest IS DISTINCT FROM ctx
               OR a.assessment_digest IS DISTINCT FROM p_assessment
            THEN RAISE EXCEPTION 'Exact current attestation required' USING ERRCODE='23514'; END IF;
            UPDATE {EVENT} SET proof=a.proof,assessment_digest=a.assessment_digest,
              recorded_at=clock_timestamp() WHERE event_id=p_event AND recorded_at IS NULL;
            IF NOT FOUND THEN RAISE EXCEPTION 'Event consumed' USING ERRCODE='23514'; END IF;
            RETURN a.assessment_digest;
          END $$""")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {WRITE}(text,text) FROM PUBLIC")
        c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {WRITE}(text,text) TO {WRITER}")

def attest(c,event,proof):
    check_runtime_role(c)
    require(scalar(c,"SELECT session_user")==RELY,"Wrong attestation login")
    context=scalar(c,f"SELECT {CONTEXT}(:e)",{"e":event})
    e=c.execute(text(f"SELECT * FROM {EVENT} WHERE event_id=:e"),{"e":event}).mappings().one()
    p=c.execute(text(f"SELECT * FROM {POLICY} WHERE key_id=:k"),{"k":e["key_id"]}).mappings().one()
    packet=snapshot(c,"handover",e["handover_id"],read_schema=SCHEMA)
    result=evaluate_signed_mass(packet,e["criterion"],proof,p["policy"],
        expected_criteria_digest=e["criterion_digest"],expected_policy_digest=e["policy_digest"],
        expected_event_id=event,now=175)
    if result["state"]!="SYNTHETIC_SIGNED_CRITERIA_MATCH":
        raise ValueError("Unqualified measurement")
    d=digest(result)
    c.execute(text(f"""INSERT INTO {ATTEST}(event_id,context_digest,proof,assessment_digest)
        VALUES (:e,:ctx,CAST(:p AS jsonb),:d)"""),
        {"e":event,"ctx":context,"p":json.dumps(proof),"d":d})
    return d

def denied(c,event,assessment,code):
    sp=c.begin_nested()
    try:
        c.execute(CALL,{"event":event,"assessment":assessment})
    except DBAPIError as exc:
        sp.rollback()
        require(getattr(exc.orig,"sqlstate",None)==code,"Unexpected attested write rejection")
    else:
        sp.rollback()
        raise RuntimeError("Unattested receipt accepted")

def run(owner):
    field,policy,event,proof,mh=prepare_fixture(owner)
    setup(owner,field,policy,event)
    passwords={r:token_hex(32) for r in (RELY,ADMIN,WRITER)}
    engines={}
    installed=False
    checks=0
    try:
        install(owner,passwords);installed=True
        for role,pw in passwords.items():
            engines[role]=create_engine(owner.url.set(username=role,password=pw),poolclass=NullPool,hide_parameters=True)
            with engines[role].begin() as c:
                check_runtime_role(c)
                require(scalar(c,"SELECT session_user")==role,"Wrong direct role");checks+=1
                for stmt in (f"UPDATE {EVENT} SET proof=NULL WHERE false",
                    f"DELETE FROM {ATTEST} WHERE false",f"UPDATE {ATTEST} SET proof=proof WHERE false",
                    "UPDATE public.work_tasks SET state='COMPLETED' WHERE false","SELECT * FROM public.settlements",
                    "SET ROLE aranya_lab"):
                    expect_sqlstate(c,stmt,"42501");checks+=1
                if role!=RELY:
                    expect_sqlstate(c,f"INSERT INTO {ATTEST} SELECT * FROM {ATTEST} WHERE false","42501");checks+=1
                if role!=WRITER:
                    expect_sqlstate(c,f"SELECT {WRITE}('{event}','{'0'*64}')","42501");checks+=1
                if role==WRITER:
                    for stmt in (f"SELECT * FROM {ATTEST}",f"SELECT * FROM {EVENT}",f"SELECT * FROM {POLICY}",
                        f"SELECT * FROM {SCHEMA}.handovers","SET ROLE "+RELY):
                        expect_sqlstate(c,stmt,"42501");checks+=1
        writer,attester,admin=engines[WRITER],engines[RELY],engines[ADMIN]
        with writer.begin() as c:
            denied(c,event,"0"*64,"23514");checks+=1
        try:
            with attester.begin() as c:
                attest(c,event,{**proof,"signature_hex":"0"*128})
        except ValueError:
            checks+=1
        else:
            raise RuntimeError("Invalid source attested")
        with attester.begin() as c:
            assessment=attest(c,event,proof);checks+=1
        with writer.begin() as c:
            denied(c,event,"0"*64,"23514");checks+=1
        with admin.begin() as c:
            c.execute(text(f"UPDATE {POLICY} SET revoked=true WHERE key_id='fixture-source'"))
        try:
            with writer.begin() as c:
                denied(c,event,assessment,"42501");checks+=1
        finally:
            with admin.begin() as c:
                c.execute(text(f"UPDATE {POLICY} SET revoked=false WHERE key_id='fixture-source'"))
        eid=field["criterion"]["measurement_id"]
        with owner.begin() as c:
            identity(c)
            c.execute(text("UPDATE public.evidence_objects SET content_hash=:h WHERE id=:e"),{"h":"0"*64,"e":eid})
        try:
            with writer.begin() as c:
                denied(c,event,assessment,"23514");checks+=1
        finally:
            with owner.begin() as c:
                identity(c)
                c.execute(text("UPDATE public.evidence_objects SET content_hash=:h WHERE id=:e"),{"h":mh,"e":eid})
        with writer.connect() as c:
            tx=c.begin()
            try:
                require(c.execute(CALL,{"event":event,"assessment":assessment}).scalar_one()==assessment,"Attested write failed")
            finally:
                tx.rollback()
        require(tuple(state(owner,event))==(None,None,None),"Rollback leaked source receipt");checks+=1
        barrier=Barrier(2,timeout=5)
        def submit():
            try:
                with writer.begin() as c:
                    c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
                    barrier.wait()
                    require(c.execute(CALL,{"event":event,"assessment":assessment}).scalar_one()==assessment,"Wrong receipt")
                return "committed"
            except DBAPIError as exc:
                return getattr(exc.orig,"sqlstate",None)
        with ThreadPoolExecutor(max_workers=2) as pool:
            fs=[pool.submit(submit) for _ in range(2)]
            results=[f.result(timeout=25) for f in fs]
        require(sorted(results)==["23514","committed"],"Attested receipt replay succeeded");checks+=2
        persisted=state(owner,event)
        require(persisted.proof==proof and persisted.assessment_digest==assessment and persisted.recorded_at is not None,"Wrong persisted attestation");checks+=1
        with writer.begin() as c:
            denied(c,event,assessment,"23514");checks+=1
        with owner.connect() as c:
            identity(c)
            require(scalar(c,"SELECT state FROM public.work_tasks WHERE id=:t",{"t":field["criterion"]["task_id"]})=="EVIDENCE_PENDING","Task exceeded authority")
            require(scalar(c,"SELECT count(*) FROM public.settlements WHERE task_id=:t",{"t":field["criterion"]["task_id"]})==0,"Unexpected settlement");checks+=2
        return {"attested_source_receipt_checks":checks,"direct_login_roles":3,
            "writer_requires_exact_attestation":True,"current_context_rechecked":True,
            "concurrent_results":sorted(results),"trusted_attester":True,
            "owner_side_definers":True,"independent_administration":False,"production_authorized":False}
    finally:
        for engine in engines.values():engine.dispose()
        with owner.begin() as c:
            identity(c)
            if installed:
                c.exec_driver_sql(f"DROP FUNCTION {WRITE}(text,text)")
                c.exec_driver_sql(f"DROP FUNCTION {CONTEXT}(text)")
                c.exec_driver_sql(f"DROP TABLE {ATTEST}")
                c.exec_driver_sql(f"DROP FUNCTION {FN}(text)")
                c.exec_driver_sql(f"DROP TRIGGER source_event_freeze ON {EVENT}")
                c.exec_driver_sql(f"DROP SCHEMA {SCHEMA} CASCADE")
            c.exec_driver_sql(f"DROP TABLE {EVENT}")
            c.exec_driver_sql(f"DROP TABLE {POLICY}")
            if installed:
                for role in passwords:
                    c.exec_driver_sql(f"DROP OWNED BY {role}")
                    c.exec_driver_sql(f"DROP ROLE {role}")

def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
        and engine.dialect.name=="postgresql","Disposable native lab required")
    check_database(engine,managed=True)
    print(json.dumps(run(engine),sort_keys=True))

if __name__=="__main__":
    main()
