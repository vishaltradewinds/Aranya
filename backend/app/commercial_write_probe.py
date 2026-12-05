"""Disposable direct-login proof of bounded commercial task write mediation.

The SECURITY DEFINER routine is installed by the lab owner and removed after
the probe. This is not a production function, runtime integration, or proof of
least-privilege definer ownership. Only a narrow transition is permitted.
"""
from concurrent.futures import ThreadPoolExecutor
from secrets import token_hex
from threading import Barrier
import json

import httpx
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

from .auth import Principal, Role, issue_token
from .db_security_probe import identity, require, scalar, expect_sqlstate
from .schema_readiness import check_runtime_role

ACTORS={
    "aranya_commercial_writer_a":("commercial-native-owner","commercial-native-a"),
    "aranya_commercial_writer_b":("commercial-native-foreign","commercial-native-b"),
}
FUNCTION="aranya_probe_commercial_transition"
CALL=text(f"SELECT public.{FUNCTION}(:task,:target)")

# No dynamic SQL, caller-supplied identity or writable session setting.
# Lock current actor/organization before locking the exact scoped task.
DDL=f"""
CREATE FUNCTION public.{FUNCTION}(p_task text,p_target text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE
    actor text;
    org text;
    old_state text;
BEGIN
    CASE session_user
        WHEN 'aranya_commercial_writer_a' THEN
            actor := 'commercial-native-owner'; org := 'commercial-native-a';
        WHEN 'aranya_commercial_writer_b' THEN
            actor := 'commercial-native-foreign'; org := 'commercial-native-b';
        ELSE RAISE EXCEPTION 'Unrecognized write authority' USING ERRCODE='42501';
    END CASE;
    PERFORM 1 FROM public.users u JOIN public.organizations o ON o.id=u.organization_id
        WHERE u.id=actor AND u.organization_id=org AND u.active
        AND u.role='PRODUCER' AND o.org_type<>'FOREST_DEPARTMENT'
        FOR SHARE OF u,o;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Current write authority required' USING ERRCODE='42501';
    END IF;
    SELECT t.state INTO old_state FROM public.work_tasks t
        JOIN public.journeys j ON j.id=t.journey_id
        JOIN public.commercial_journey_scope s ON s.journey_id=j.id
        WHERE t.id=p_task AND s.owner_id=actor AND s.organization_id=org
        AND j.stakeholder_id=s.owner_id AND j.state='INTENT_CONFIRMED'
        FOR UPDATE OF t;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Task authority required' USING ERRCODE='42501';
    END IF;
    IF NOT COALESCE(
          (old_state='OPEN' AND p_target='ACCEPTED')
          OR (old_state='ACCEPTED' AND p_target='IN_PROGRESS')
          OR (old_state='IN_PROGRESS' AND p_target='EVIDENCE_PENDING'), false) THEN
        RAISE EXCEPTION 'Transition not qualified' USING ERRCODE='23514';
    END IF;
    UPDATE public.work_tasks SET state=p_target,updated_at=clock_timestamp()
        WHERE id=p_task;
    RETURN p_target;
END;
$$
"""

def create_task(actor,org):
    token=issue_token(Principal(actor,org,Role.PRODUCER),expires_minutes=5)
    with httpx.Client(base_url="http://127.0.0.1:8000/api/v1/",timeout=15,
            trust_env=False,headers={"Authorization":"Bearer "+token}) as client:
        def post(path,code,body):
            r=client.post(path,json=body)
            require(r.status_code==code,"Commercial write fixture setup failed")
            return r.json()
        j=post("journeys",201,{"message":"I have 2 kg bamboo"})["id"]
        post("journeys/"+j+"/advance",200,{"state":"INTENT_CONFIRMED","next_action":"ignored"})
        return post("work/tasks",201,{"journey_id":j,"task_type":"SERVICE",
            "title":"Synthetic restricted write proof","evidence_required":["DOCUMENT"]})["id"]

def setup(owner,passwords):
    with owner.begin() as c:
        identity(c)
        require(scalar(c,"SELECT to_regprocedure(:fn) IS NULL",{"fn":FUNCTION+"(text,text)"}),"Probe function already exists")
        for role in ACTORS:
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Probe login already exists")
        c.exec_driver_sql(DDL)
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION public.{FUNCTION}(text,text) FROM PUBLIC")
        for role,password in passwords.items():
            c.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{password}' "
                "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.exec_driver_sql(f"GRANT CONNECT ON DATABASE aranya_lab TO {role}")
            c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
            c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION public.{FUNCTION}(text,text) TO {role}")

def cleanup(owner):
    with owner.begin() as c:
        identity(c)
        c.exec_driver_sql(f"DROP FUNCTION public.{FUNCTION}(text,text)")
        for role in ACTORS:
            c.exec_driver_sql(f"DROP OWNED BY {role}")
            c.exec_driver_sql(f"DROP ROLE {role}")
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Role cleanup failed")
        require(scalar(c,"SELECT to_regprocedure(:fn) IS NULL",{"fn":FUNCTION+"(text,text)"}),"Function cleanup failed")

def denied(c,task,target,code):
    sp=c.begin_nested()
    try:
        c.execute(CALL,{"task":task,"target":target})
    except DBAPIError as exc:
        sp.rollback()
        require(getattr(exc.orig,"sqlstate",None)==code,"Unexpected transition denial")
    else:
        sp.rollback()
        raise RuntimeError("Forbidden transition succeeded")

def run(owner):
    roles=tuple(ACTORS)
    with owner.connect() as c:
        identity(c)
        for actor,org in ACTORS.values():
            require(scalar(c,"SELECT count(*) FROM users WHERE id=:u AND organization_id=:o AND active AND role='PRODUCER'",
                           {"u":actor,"o":org})==1,"Current fixture actor unavailable")
    tasks={role:create_task(*ACTORS[role]) for role in roles}
    passwords={role:token_hex(32) for role in roles}
    setup(owner,passwords)
    engines={}
    checks=0
    def state(task):
        with owner.connect() as c:
            identity(c)
            return scalar(c,"SELECT state FROM public.work_tasks WHERE id=:t",{"t":task})
    try:
        for role in roles:
            engines[role]=create_engine(owner.url.set(username=role,password=passwords[role]),
                poolclass=NullPool,hide_parameters=True)
        for role in roles:
            task=tasks[role]
            foreign=tasks[roles[1] if role==roles[0] else roles[0]]
            with engines[role].connect() as c:
                tx=c.begin()
                try:
                    check_runtime_role(c)
                    require(tuple(c.execute(text("SELECT current_database(),session_user,current_user")).one())==
                            ("aranya_lab",role,role),"Not a direct restricted writer login")
                    checks+=2
                    for statement in (
                        "SELECT * FROM public.work_tasks",
                        "UPDATE public.work_tasks SET state='COMPLETED' WHERE false",
                        "INSERT INTO public.work_tasks SELECT * FROM public.work_tasks WHERE false",
                        "DELETE FROM public.work_tasks WHERE false",
                        "TRUNCATE public.work_tasks",
                        "UPDATE public.users SET active=true WHERE false",
                        "SELECT * FROM public.forest_units",
                        "SELECT * FROM public.commercial_task_evidence",
                        "SELECT * FROM public.settlements",
                        "SET ROLE aranya_lab",
                        "SET ROLE "+(roles[1] if role==roles[0] else roles[0]),
                        "CREATE TABLE public.aranya_commercial_forbidden(id integer)",
                    ):
                        expect_sqlstate(c,statement,"42501");checks+=1
                    for t,target,code in ((foreign,"ACCEPTED","42501"),
                        ("missing-task","ACCEPTED","42501"),
                        (task,"COMPLETED","23514"),(task,None,"23514"),
                        (task,"IN_PROGRESS","23514")):
                        denied(c,t,target,code);checks+=1
                    require(c.execute(CALL,{"task":task,"target":"ACCEPTED"}).scalar_one()=="ACCEPTED","Exact transition failed")
                    checks+=1
                    denied(c,task,"ACCEPTED","23514");checks+=1
                finally:
                    tx.rollback()
            require(state(task)=="OPEN","Rolled-back transition persisted")
            checks+=1

        # Revoke between transactions on the same direct connection.
        role=roles[0];actor,org=ACTORS[role];task=tasks[role]
        with engines[role].connect() as c:
            c.execute(text("SELECT 1"));c.commit()
            with owner.begin() as a:
                identity(a)
                require(a.execute(text("UPDATE public.users SET active=false WHERE id=:u AND organization_id=:o"),
                                 {"u":actor,"o":org}).rowcount==1,"Identity revocation failed")
            try:
                denied(c,task,"ACCEPTED","42501");checks+=1
                c.commit()
            finally:
                c.rollback()
                with owner.begin() as a:
                    identity(a)
                    require(a.execute(text("UPDATE public.users SET active=true WHERE id=:u AND organization_id=:o"),
                                     {"u":actor,"o":org}).rowcount==1,"Identity restoration failed")
            require(c.execute(CALL,{"task":task,"target":"ACCEPTED"}).scalar_one()=="ACCEPTED","Restored authority failed")
            c.rollback();checks+=1

        # Independent actual logins race for the exact same OPEN task.
        barrier=Barrier(2,timeout=5)
        def submit():
            try:
                with engines[role].begin() as c:
                    c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
                    barrier.wait()
                    require(c.execute(CALL,{"task":task,"target":"ACCEPTED"}).scalar_one()=="ACCEPTED","Transition mismatch")
                return "committed"
            except DBAPIError as exc:
                return getattr(exc.orig,"sqlstate",None)
        with ThreadPoolExecutor(max_workers=2) as pool:
            fs=[pool.submit(submit) for _ in range(2)]
            results=[f.result(timeout=25) for f in fs]
        require(sorted(results)==["23514","committed"],"Concurrent transition did not commit exactly once")
        checks+=2
        require(state(task)=="ACCEPTED" and state(tasks[roles[1]])=="OPEN","Cross-tenant state changed")
        checks+=1
        with engines[role].begin() as c:
            require(c.execute(CALL,{"task":task,"target":"IN_PROGRESS"}).scalar_one()=="IN_PROGRESS","Progress failed")
            require(c.execute(CALL,{"task":task,"target":"EVIDENCE_PENDING"}).scalar_one()=="EVIDENCE_PENDING","Evidence stage failed")
            denied(c,task,"COMPLETED","23514");checks+=3
        require(state(task)=="EVIDENCE_PENDING","Final bounded state mismatch")
        checks+=1
        return {"restricted_commercial_write_checks":checks,"direct_writer_logins":2,
                "concurrent_transition_results":sorted(results),"same_connection_revocation":True,
                "owner_side_definer":True,"api_runtime_mediated":False,
                "production_roles_qualified":False,"production_authorized":False}
    finally:
        for engine in engines.values():
            engine.dispose()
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
