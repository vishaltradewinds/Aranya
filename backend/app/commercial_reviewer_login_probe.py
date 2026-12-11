"""PC-02.4B.4A: disposable PostgreSQL independent reviewer read qualification.

Only the synthetic commercial lab. No production policy installation, writer
privileges, or statutory authority. Reuse the existing grants and evidence.
"""
import json
import re
from pathlib import Path
from traceback import extract_tb
from secrets import token_hex
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from .db_security_probe import identity, require, scalar, expect_sqlstate

REVIEWER = "aranya_commercial_review_b"
SAME = "aranya_commercial_review_a"
ROLES = (REVIEWER, SAME)
GATE = "aranya_probe_review_task"
EVIDENCE = "aranya_probe_review_evidence"
TABLES = {
    "work_tasks": f"public.{GATE}(id)",
    "commercial_task_review_grants": f"public.{GATE}(task_id) AND reviewer_id = CASE session_user "
        f"WHEN '{REVIEWER}' THEN 'commercial-native-reviewer' WHEN '{SAME}' THEN 'commercial-native-same' END",
    "commercial_task_evidence": f"public.{EVIDENCE}(evidence_id)",
    "evidence_objects": f"public.{EVIDENCE}(id)",
    "work_outcomes": f"public.{GATE}(task_id)",
    "commercial_outcome_manifests": f"public.{GATE}(task_id) AND EXISTS "
        "(SELECT 1 FROM public.work_outcomes o WHERE o.id=commercial_outcome_manifests.outcome_id "
        "AND o.task_id=commercial_outcome_manifests.task_id)",
    "commercial_outcome_reviews": f"public.{GATE}(task_id) AND public.{EVIDENCE}(evidence_id) AND EXISTS "
        "(SELECT 1 FROM public.work_outcomes o WHERE o.id=commercial_outcome_reviews.outcome_id "
        "AND o.task_id=commercial_outcome_reviews.task_id)",
}


def setup(owner, passwords):
    with owner.begin() as c:
        identity(c)
        for role in ROLES:
            require(scalar(c, "SELECT count(*) FROM pg_roles WHERE rolname=:r", {"r":role}) == 0,
                    "Reviewer role already exists")
        for table in TABLES:
            require(scalar(c, "SELECT NOT relrowsecurity AND NOT relforcerowsecurity FROM pg_class "
                           "WHERE oid=to_regclass(:t)", {"t":"public."+table}), "Existing RLS")
            require(scalar(c, "SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename=:t",
                           {"t":table}) == 0, "Existing policies")
        for fn in (GATE, EVIDENCE):
            require(scalar(c, "SELECT to_regprocedure(:f) IS NULL", {"f":"public."+fn+"(text)"}),
                    "Probe function already exists")
        # Fixed login mapping: never accept caller-supplied actor or tenant.
        # SECURITY DEFINER is owned by the disposable lab owner only; fixed
        # search_path, schema-qualified reads, no dynamic SQL or broad results.
        c.exec_driver_sql(f"""CREATE FUNCTION public.{GATE}(p_task text)
          RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
          SELECT EXISTS (
            SELECT 1 FROM public.commercial_task_review_grants g
            JOIN public.users u ON u.id=g.reviewer_id AND u.organization_id=g.reviewer_org_id
            JOIN public.organizations o ON o.id=u.organization_id
            JOIN public.work_tasks t ON t.id=g.task_id
            JOIN public.journeys j ON j.id=t.journey_id
            JOIN public.commercial_journey_scope s ON s.journey_id=j.id AND s.owner_id=j.stakeholder_id
            WHERE t.id=p_task AND g.active AND btrim(g.authority_ref)<>'' AND u.active
            AND u.role='COMPLIANCE' AND o.org_type<>'FOREST_DEPARTMENT'
            AND s.owner_id<>u.id AND s.organization_id<>u.organization_id
            AND ((session_user='{REVIEWER}' AND u.id='commercial-native-reviewer'
                  AND u.organization_id='commercial-native-b')
              OR (session_user='{SAME}' AND u.id='commercial-native-same'
                  AND u.organization_id='commercial-native-a')))
          $$""")
        c.exec_driver_sql(f"""CREATE FUNCTION public.{EVIDENCE}(p_evidence text)
          RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
          SELECT EXISTS (
            SELECT 1 FROM public.commercial_task_evidence e
            JOIN public.evidence_objects r ON r.id=e.evidence_id
            JOIN public.work_tasks t ON t.id=e.task_id
            JOIN public.commercial_journey_scope s ON s.journey_id=t.journey_id
            WHERE e.evidence_id=p_evidence AND public.{GATE}(e.task_id)
              AND e.owner_id=s.owner_id AND e.organization_id=s.organization_id
              AND r.entity_id=e.task_id AND r.captured_by=e.owner_id AND r.content_hash=e.content_hash
              AND r.evidence_type=e.evidence_type AND r.storage_status='DB_STORED'
              AND r.size_bytes=length(e.payload)
              AND encode(sha256(e.payload),'hex')=e.content_hash)
          $$""")
        for fn in (GATE, EVIDENCE):
            c.exec_driver_sql(f"REVOKE ALL ON FUNCTION public.{fn}(text) FROM PUBLIC")
        for role in ROLES:
            c.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{passwords[role]}' "
                              "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.exec_driver_sql(f"GRANT CONNECT ON DATABASE aranya_lab TO {role}")
            c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
            for fn in (GATE, EVIDENCE):
                c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION public.{fn}(text) TO {role}")
            for table, pred in TABLES.items():
                c.exec_driver_sql(f"GRANT SELECT ON public.{table} TO {role}")
                c.exec_driver_sql(f"CREATE POLICY {role}_select ON public.{table} "
                                  f"FOR SELECT TO {role} USING ({pred})")
        for table in TABLES:
            c.exec_driver_sql(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")


def cleanup(owner):
    with owner.begin() as c:
        identity(c)
        for table in TABLES:
            for role in ROLES:
                c.exec_driver_sql(f"DROP POLICY {role}_select ON public.{table}")
            c.exec_driver_sql(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")
        for fn in (EVIDENCE,GATE):
            c.exec_driver_sql(f"DROP FUNCTION public.{fn}(text)")
        for role in ROLES:
            c.exec_driver_sql(f"DROP OWNED BY {role}")
            c.exec_driver_sql(f"DROP ROLE {role}")
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,
                    "Role cleanup failed")
        for table in TABLES:
            require(scalar(c,"SELECT NOT relrowsecurity FROM pg_class WHERE oid=to_regclass(:t)",
                           {"t":"public."+table}),"RLS cleanup failed")
            require(scalar(c,"SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename=:t",
                           {"t":table})==0,"Policy cleanup failed")


def run(owner):
    # Existing PC-02.4B.2 and B.3 fixtures: 2 independently granted reviewed
    # tasks, an ungranted sibling in the same journey, peer and foreign decoys.
    with owner.begin() as c:
        identity(c)
        granted=set(c.execute(text("SELECT task_id FROM commercial_task_review_grants "
                                   "WHERE reviewer_id='commercial-native-reviewer' AND active")).scalars())
        all_tasks=set(c.execute(text("SELECT id FROM work_tasks")).scalars())
        require(len(granted)==2 and len(all_tasks-granted)==3,"Unexpected commercial fixture")
        target=scalar(c,"SELECT m.task_id FROM commercial_outcome_manifests m "
                        "JOIN commercial_outcome_reviews r ON r.outcome_id=m.outcome_id")
        require(target in granted,"Missing multi-object reviewed task")
        second=next(iter(granted-{target}))
        expected_evidence=set(c.execute(text("SELECT evidence_id FROM commercial_task_evidence "
                                             "WHERE task_id IN (:a,:b)"),{"a":target,"b":second}).scalars())
        require(len(expected_evidence)==3,"Unexpected evidence fixture")
    passwords={role:token_hex(32) for role in ROLES}
    setup(owner,passwords)
    checks=0
    try:
        for role in ROLES:
            engine=create_engine(owner.url.set(username=role,password=passwords[role]),
                                 poolclass=NullPool,hide_parameters=True)
            try:
                with engine.connect() as c:
                    def check(value,message):
                        nonlocal checks
                        require(value,message)
                        checks+=1
                    check(tuple(c.execute(text("SELECT current_database(),session_user,current_user")).one())
                          ==("aranya_lab",role,role),"Not direct reviewer login")
                    check(scalar(c,"SELECT rolcanlogin AND NOT (rolsuper OR rolbypassrls OR rolcreaterole "
                                   "OR rolcreatedb OR rolreplication OR rolinherit) FROM pg_roles "
                                   "WHERE rolname=current_user"),"Unsafe reviewer login")
                    check(scalar(c,"SELECT count(*) FROM pg_auth_members WHERE member="
                                   "(SELECT oid FROM pg_roles WHERE rolname=current_user)")==0,"Unexpected membership")
                    expected=granted if role==REVIEWER else set()
                    check(set(c.execute(text("SELECT id FROM work_tasks")).scalars())==expected,"Task scope mismatch")
                    check(set(c.execute(text("SELECT evidence_id FROM commercial_task_evidence")).scalars())==
                          (expected_evidence if role==REVIEWER else set()),"Evidence custody scope mismatch")
                    check(set(c.execute(text("SELECT id FROM evidence_objects")).scalars())==
                          (expected_evidence if role==REVIEWER else set()),"Registry scope mismatch")
                    for table,count in (("commercial_task_review_grants",2),("work_outcomes",2),
                                        ("commercial_outcome_manifests",1),("commercial_outcome_reviews",2)):
                        check(scalar(c,f"SELECT count(*) FROM public.{table}")==
                              (count if role==REVIEWER else 0),f"Unexpected {table} scope")
                    for t in all_tasks-expected:
                        check(not scalar(c,f"SELECT public.{GATE}(:t)",{"t":t}),"Unauthorized task gate")
                    for stmt in (
                        "SELECT * FROM public.users","SELECT * FROM public.organizations",
                        "SELECT * FROM public.journeys","SELECT * FROM public.commercial_journey_scope",
                        "SELECT * FROM public.forest_units","SELECT * FROM public.settlements",
                        "UPDATE public.commercial_task_review_grants SET active=true WHERE false",
                        "UPDATE public.work_outcomes SET state='DOCUMENTED' WHERE false",
                        "UPDATE public.commercial_task_evidence SET payload=payload WHERE false",
                        "INSERT INTO public.commercial_outcome_reviews SELECT * FROM public.commercial_outcome_reviews WHERE false",
                        "DELETE FROM public.commercial_outcome_reviews WHERE false",
                        "TRUNCATE public.commercial_outcome_reviews",
                        "ALTER TABLE public.work_tasks DISABLE ROW LEVEL SECURITY",
                        "SET ROLE aranya_lab",f"SET ROLE {SAME if role==REVIEWER else REVIEWER}",
                        "CREATE TABLE public.aranya_review_forbidden(id integer)",
                    ):
                        expect_sqlstate(c,stmt,"42501")
                        checks+=1
                    c.commit()
                    if role!=REVIEWER:
                        continue
                    # Revocation is scoped to one task; the other grant survives.
                    q={"t":target}
                    with owner.begin() as a:
                        identity(a)
                        require(a.execute(text("UPDATE commercial_task_review_grants SET active=false "
                                               "WHERE task_id=:t AND reviewer_id='commercial-native-reviewer'"),q).rowcount==1,
                                "Revocation failed")
                    try:
                        check(set(c.execute(text("SELECT id FROM work_tasks")).scalars())=={second},
                              "Revocation affected wrong task scope")
                        check(scalar(c,"SELECT count(*) FROM commercial_task_evidence")==1,"Revoked evidence visible")
                        check(scalar(c,"SELECT count(*) FROM commercial_outcome_manifests")==0,"Revoked manifest visible")
                        check(scalar(c,"SELECT count(*) FROM commercial_outcome_reviews")==1,"Revoked receipt visible")
                        c.commit()
                    finally:
                        c.rollback()
                        with owner.begin() as a:
                            a.execute(text("UPDATE commercial_task_review_grants SET active=true "
                                           "WHERE task_id=:t AND reviewer_id='commercial-native-reviewer'"),q)
                    check(set(c.execute(text("SELECT id FROM work_tasks")).scalars())==granted,"Grant restore failed")
                    c.commit()
                    with owner.begin() as a:
                        a.execute(text("UPDATE users SET active=false WHERE id='commercial-native-reviewer'"))
                    try:
                        for table in TABLES:
                            check(scalar(c,f"SELECT count(*) FROM public.{table}")==0,"Inactive reviewer retained scope")
                        c.commit()
                    finally:
                        c.rollback()
                        with owner.begin() as a:
                            a.execute(text("UPDATE users SET active=true WHERE id='commercial-native-reviewer'"))
                    check(set(c.execute(text("SELECT id FROM work_tasks")).scalars())==granted,"Identity restore failed")
            finally:
                engine.dispose()
    finally:
        cleanup(owner)
    return {"restricted_commercial_reviewer_sql_checks":checks,"direct_reviewer_logins":2,
            "temporary_rls_tables":len(TABLES),"same_org_denied":True,"same_connection_revocation":True,
            "commercial_writes_qualified":False,"production_authorized":False}


def main():
    from .db import engine,RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and engine.dialect.name=="postgresql","Disposable commercial lab required")
    check_database(engine,managed=True)
    try:
        result=run(engine)
    except Exception as exc:
        state=getattr(getattr(exc,"orig",None),"sqlstate",None)
        print(json.dumps({"reviewer_probe_failure_type":type(exc).__name__,
                          "frames":[f"{x.name}:{x.lineno}" for x in extract_tb(exc.__traceback__)
                                    if Path(x.filename).name=="commercial_reviewer_login_probe.py"],
                          "sqlstate":state if isinstance(state,str) and re.fullmatch("[0-9A-Z]{5}",state)
                          else None}),flush=True)
        raise RuntimeError("Disposable reviewer read qualification failed") from None
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
