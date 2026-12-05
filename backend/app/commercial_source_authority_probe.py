"""Disposable restricted source acceptance and separate revocation authority.

Exact-event owner-owned security-barrier views and a fixed lock helper mediate
business reads. The relying party is trusted to perform Python cryptographic
verification before updating its result columns. This does not protect against
a compromised relying-party service or privileged database administrator.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from secrets import token_hex
from sqlalchemy import create_engine,text
from sqlalchemy.pool import NullPool
from .commercial_source_event_probe import POLICY,EVENT,prepare_fixture,setup,consume,state
from .commercial_verify_worker import digest
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role

RELY="aranya_probe_source_relying"
ADMIN="aranya_probe_source_revocation"
SCHEMA="aranya_probe_source_read"
FN="public.aranya_probe_lock_source_context"

# Each view exposes only the one registered event's exact canonical records.
VIEWS={
    "handovers":f"SELECT h.id,h.task_id,h.from_party,h.to_party,h.quantity,h.unit,h.notes,h.evidence_id,h.state,h.accepted_by FROM public.handovers h JOIN {EVENT} e ON e.handover_id=h.id",
    "commercial_handover_scope":f"SELECT s.handover_id,s.task_id,s.organization_id,s.journey_id,s.sender_id,s.recipient_id FROM public.commercial_handover_scope s JOIN {EVENT} e ON e.handover_id=s.handover_id",
    "commercial_handover_packets":f"SELECT p.handover_id,p.packet,p.packet_digest FROM public.commercial_handover_packets p JOIN {EVENT} e ON e.handover_id=p.handover_id",
    "commercial_handover_acknowledgements":f"SELECT a.handover_id,a.recipient_id,a.packet_digest,a.note FROM public.commercial_handover_acknowledgements a JOIN {EVENT} e ON e.handover_id=a.handover_id",
    "work_tasks":f"SELECT t.id,t.journey_id,t.evidence_required,t.state FROM public.work_tasks t JOIN public.handovers h ON h.task_id=t.id JOIN {EVENT} e ON e.handover_id=h.id",
    "journeys":f"SELECT j.id,j.stakeholder_id FROM public.journeys j JOIN public.work_tasks t ON t.journey_id=j.id JOIN public.handovers h ON h.task_id=t.id JOIN {EVENT} e ON e.handover_id=h.id",
    "commercial_journey_scope":f"SELECT s.journey_id,s.owner_id,s.organization_id FROM public.commercial_journey_scope s JOIN public.work_tasks t ON t.journey_id=s.journey_id JOIN public.handovers h ON h.task_id=t.id JOIN {EVENT} e ON e.handover_id=h.id",
    "commercial_task_evidence":f"SELECT v.evidence_id,v.task_id,v.owner_id,v.organization_id,v.evidence_type,v.content_hash,v.payload FROM public.commercial_task_evidence v JOIN {EVENT} e ON e.evidence_id=v.evidence_id",
    "evidence_objects":f"SELECT v.id,v.entity_id,v.captured_by,v.evidence_type,v.content_hash,v.size_bytes,v.storage_status FROM public.evidence_objects v JOIN {EVENT} e ON e.evidence_id=v.id",
}

def roles(owner,passwords):
    with owner.begin() as c:
        identity(c)
        require(scalar(c,"SELECT to_regnamespace(:s) IS NULL AND to_regprocedure(:f) IS NULL",
            {"s":SCHEMA,"f":FN+"(text)"}),"Existing scope objects")
        for role,pw in passwords.items():
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Existing source role")
            c.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{pw}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.exec_driver_sql(f"GRANT CONNECT ON DATABASE aranya_lab TO {role}")
            c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
        c.exec_driver_sql(f"CREATE SCHEMA {SCHEMA}")
        c.exec_driver_sql(f"REVOKE ALL ON SCHEMA {SCHEMA} FROM PUBLIC")
        for name,query in VIEWS.items():
            c.exec_driver_sql(f"CREATE VIEW {SCHEMA}.{name} WITH (security_barrier=true) AS {query}")
        c.exec_driver_sql(f"GRANT USAGE ON SCHEMA {SCHEMA} TO {RELY}")
        c.exec_driver_sql(f"GRANT SELECT ON ALL TABLES IN SCHEMA {SCHEMA} TO {RELY}")
        c.exec_driver_sql(f"GRANT SELECT ON {EVENT},{POLICY} TO {RELY}")
        c.exec_driver_sql(f"GRANT UPDATE (proof,assessment_digest,recorded_at) ON {EVENT} TO {RELY}")
        c.exec_driver_sql(f"GRANT SELECT (key_id,revoked), UPDATE (revoked) ON {POLICY} TO {ADMIN}")
        # Freeze event bindings and accepted result against the ordinary roles,
        # including subsequent UPDATE through the permitted result columns.
        c.exec_driver_sql(f"""CREATE FUNCTION {SCHEMA}.freeze_event() RETURNS trigger
            LANGUAGE plpgsql SET search_path=pg_catalog AS $$
            BEGIN
              IF OLD.recorded_at IS NOT NULL THEN
                RAISE EXCEPTION 'Recorded event immutable' USING ERRCODE='23514';
              END IF;
              IF NEW.event_id IS DISTINCT FROM OLD.event_id OR NEW.key_id IS DISTINCT FROM OLD.key_id
                 OR NEW.evidence_id IS DISTINCT FROM OLD.evidence_id OR NEW.handover_id IS DISTINCT FROM OLD.handover_id
                 OR NEW.criterion IS DISTINCT FROM OLD.criterion OR NEW.criterion_digest IS DISTINCT FROM OLD.criterion_digest
                 OR NEW.policy_digest IS DISTINCT FROM OLD.policy_digest OR NEW.measurement_hash IS DISTINCT FROM OLD.measurement_hash
              THEN RAISE EXCEPTION 'Event binding immutable' USING ERRCODE='23514'; END IF;
              RETURN NEW;
            END $$""")
        c.exec_driver_sql(f"CREATE TRIGGER source_event_freeze BEFORE UPDATE ON {EVENT} FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.freeze_event()")
        c.exec_driver_sql(f"""CREATE FUNCTION {FN}(p_event text) RETURNS boolean
            LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
            DECLARE e record;
            BEGIN
              IF session_user<>'{RELY}' THEN RAISE EXCEPTION 'Source relying role required' USING ERRCODE='42501'; END IF;
              SELECT event_id,key_id,handover_id,evidence_id INTO e FROM {EVENT}
                WHERE event_id=p_event AND recorded_at IS NULL FOR UPDATE;
              IF NOT FOUND THEN RAISE EXCEPTION 'Source event unavailable' USING ERRCODE='42501'; END IF;
              PERFORM 1 FROM {POLICY} WHERE key_id=e.key_id FOR SHARE;
              IF NOT FOUND THEN RAISE EXCEPTION 'Source policy unavailable' USING ERRCODE='42501'; END IF;
              PERFORM 1 FROM public.work_tasks t JOIN public.handovers h ON h.task_id=t.id
                WHERE h.id=e.handover_id FOR UPDATE OF t,h;
              IF NOT FOUND THEN RAISE EXCEPTION 'Source context unavailable' USING ERRCODE='42501'; END IF;
              PERFORM 1 FROM public.evidence_objects WHERE id=e.evidence_id FOR SHARE;
              IF NOT FOUND THEN RAISE EXCEPTION 'Source evidence unavailable' USING ERRCODE='42501'; END IF;
              RETURN true;
            END $$""")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {FN}(text) FROM PUBLIC")
        c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {FN}(text) TO {RELY}")

def reject(engine,event,proof):
    try:
        with engine.begin() as c:
            consume(c,event,proof,restricted=True)
    except ValueError:
        return
    raise RuntimeError("Forbidden restricted source acceptance")

def run(owner):
    field,policy,event,proof,mh=prepare_fixture(owner)
    setup(owner,field,policy,event)
    passwords={r:token_hex(32) for r in (RELY,ADMIN)}
    engines={}
    installed=False
    checks=0
    try:
        roles(owner,passwords);installed=True
        for role,pw in passwords.items():
            engines[role]=create_engine(owner.url.set(username=role,password=pw),poolclass=NullPool,hide_parameters=True)
            with engines[role].begin() as c:
                check_runtime_role(c)
                require(tuple(c.execute(text("SELECT current_database(),session_user,current_user")).one())==("aranya_lab",role,role),"Wrong direct login");checks+=1
                for stmt in ("SELECT * FROM public.handovers","SELECT * FROM public.commercial_task_evidence",
                    "SELECT * FROM public.evidence_objects","SELECT * FROM public.forest_units",
                    "SELECT * FROM public.settlements","UPDATE public.work_tasks SET state='COMPLETED' WHERE false",
                    "UPDATE public.evidence_objects SET content_hash='forged' WHERE false",
                    "SET ROLE aranya_lab","SET ROLE "+(ADMIN if role==RELY else RELY),
                    f"DELETE FROM {EVENT} WHERE false",f"TRUNCATE {EVENT}",
                    f"UPDATE {POLICY} SET policy_digest='forged' WHERE false"):
                    expect_sqlstate(c,stmt,"42501");checks+=1
                if role==RELY:
                    for stmt in (f"UPDATE {POLICY} SET revoked=true WHERE false",
                        f"UPDATE {EVENT} SET measurement_hash='forged' WHERE false",
                        f"INSERT INTO {EVENT} SELECT * FROM {EVENT} WHERE false"):
                        expect_sqlstate(c,stmt,"42501");checks+=1
                    # PostgreSQL rejects this join view at rewrite time (55000),
                    # before its ACL check. Independently require no UPDATE
                    # privileges at table or column level.
                    for view in VIEWS:
                        require(not scalar(c,"SELECT has_table_privilege(current_user,:v,'UPDATE') OR has_any_column_privilege(current_user,:v,'UPDATE')",
                            {"v":SCHEMA+"."+view}),"Unexpected view mutation privilege");checks+=1
                    expect_sqlstate(c,f"UPDATE {SCHEMA}.handovers SET state='ACCEPTED' WHERE false","55000");checks+=1
                    require(scalar(c,f"SELECT count(*) FROM {SCHEMA}.handovers")==1,"Unexpected handover scope")
                    require(scalar(c,f"SELECT count(*) FROM {SCHEMA}.commercial_task_evidence")==1,"Unexpected evidence scope");checks+=2
                else:
                    for stmt in (f"SELECT * FROM {EVENT}",f"UPDATE {EVENT} SET proof=NULL WHERE false",
                        f"SELECT * FROM {SCHEMA}.handovers",f"SELECT {FN}('{event}')"):
                        expect_sqlstate(c,stmt,"42501");checks+=1
        rely,admin=engines[RELY],engines[ADMIN]
        reject(rely,event,{**proof,"signature_hex":"0"*128});checks+=1
        with admin.begin() as c:
            require(c.execute(text(f"UPDATE {POLICY} SET revoked=true WHERE key_id='fixture-source'")).rowcount==1,"Revocation failed")
        try:
            reject(rely,event,proof);checks+=1
            require(tuple(state(owner,event))==(None,None,None),"Revoked event recorded");checks+=1
        finally:
            with admin.begin() as c:
                c.execute(text(f"UPDATE {POLICY} SET revoked=false WHERE key_id='fixture-source'"))
        with rely.connect() as c:
            tx=c.begin()
            try:
                tentative=consume(c,event,proof,restricted=True)
                require(tentative["source_signature_verified"],"Source signature not verified")
            finally:
                tx.rollback()
        require(tuple(state(owner,event))==(None,None,None),"Rollback leaked event");checks+=1
        barrier=Barrier(2,timeout=5)
        def submit():
            try:
                with rely.begin() as c:
                    c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
                    barrier.wait()
                    consume(c,event,proof,restricted=True)
                return "committed"
            except ValueError:
                return "rejected"
        with ThreadPoolExecutor(max_workers=2) as pool:
            fs=[pool.submit(submit) for _ in range(2)]
            outcomes=[f.result(timeout=25) for f in fs]
        require(sorted(outcomes)==["committed","rejected"],"Restricted replay succeeded");checks+=2
        persisted=state(owner,event)
        require(persisted.proof==proof and persisted.assessment_digest==digest(tentative),"Source receipt mismatch");checks+=1
        reject(rely,event,proof);checks+=1
        with rely.begin() as c:
            expect_sqlstate(c,f"UPDATE {EVENT} SET proof=NULL WHERE event_id='{event}'","23514");checks+=1
        with owner.connect() as c:
            identity(c)
            require(scalar(c,"SELECT count(*) FROM public.settlements WHERE task_id=:t",{"t":field["criterion"]["task_id"]})==0,"Unexpected settlement");checks+=1
        return {"restricted_source_authority_checks":checks,"direct_relying_and_revocation_logins":2,
            "event_scoped_business_views":True,"owner_side_lock_helper":True,"trusted_relying_service":True,
            "concurrent_results":sorted(outcomes),"independent_administration":False,
            "production_authorized":False}
    finally:
        for engine in engines.values():engine.dispose()
        with owner.begin() as c:
            identity(c)
            if installed:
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
