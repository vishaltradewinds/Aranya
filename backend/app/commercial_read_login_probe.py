"""PC-02.4B.3: actual restricted commercial owner read logins.

Temporary actor-bound RLS on the disposable combined lab only. No permanent
policy installation, reviewer login, write mediation or production profile.
Run after commercial_native_probe in a clean disposable commercial lab.
"""
import json
from secrets import token_hex
import httpx
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from .auth import Principal, Role, issue_token
from .db_security_probe import identity, require, scalar, expect_sqlstate

ACTORS = {
    "aranya_commercial_read_a": ("commercial-native-a", "commercial-native-owner"),
    "aranya_commercial_read_b": ("commercial-native-b", "commercial-native-foreign"),
}
TABLES = ("organizations", "users", "commercial_journey_scope", "journeys", "work_tasks",
          "commercial_task_evidence", "evidence_objects", "work_outcomes",
          "commercial_outcome_manifests", "commercial_outcome_reviews")


def predicates(role):
    # Only these closed, module-defined role/identity literals enter DDL.
    org, actor = ACTORS[role]
    o, u = "'" + org + "'", "'" + actor + "'"
    active = ("EXISTS (SELECT 1 FROM public.users u JOIN public.organizations o "
              "ON o.id=u.organization_id WHERE u.id=" + u + " AND u.organization_id=" + o +
              " AND u.active AND u.role='PRODUCER' AND o.org_type <> 'FOREST_DEPARTMENT')")
    return {
        "organizations": f"id={o} AND org_type <> 'FOREST_DEPARTMENT'",
        "users": f"id={u} AND organization_id={o} AND active AND role='PRODUCER'",
        "commercial_journey_scope": f"owner_id={u} AND organization_id={o} AND {active}",
        "journeys": f"stakeholder_id={u} AND EXISTS (SELECT 1 FROM public.commercial_journey_scope s "
                    "WHERE s.journey_id=journeys.id)",
        "work_tasks": "EXISTS (SELECT 1 FROM public.journeys j WHERE j.id=work_tasks.journey_id)",
        "commercial_task_evidence": f"owner_id={u} AND organization_id={o} AND EXISTS "
                    "(SELECT 1 FROM public.work_tasks t WHERE t.id=commercial_task_evidence.task_id)",
        "evidence_objects": "EXISTS (SELECT 1 FROM public.commercial_task_evidence e "
                    "WHERE e.evidence_id=evidence_objects.id AND e.task_id=evidence_objects.entity_id "
                    "AND e.owner_id=evidence_objects.captured_by AND e.content_hash=evidence_objects.content_hash "
                    "AND e.evidence_type=evidence_objects.evidence_type "
                    "AND length(e.payload)=evidence_objects.size_bytes AND evidence_objects.storage_status='DB_STORED')",
        "work_outcomes": "EXISTS (SELECT 1 FROM public.work_tasks t WHERE t.id=work_outcomes.task_id)",
        "commercial_outcome_manifests": "EXISTS (SELECT 1 FROM public.work_outcomes o "
                    "WHERE o.id=commercial_outcome_manifests.outcome_id AND o.task_id=commercial_outcome_manifests.task_id)",
        "commercial_outcome_reviews": "EXISTS (SELECT 1 FROM public.work_outcomes o "
                    "JOIN public.commercial_task_evidence e ON e.evidence_id=commercial_outcome_reviews.evidence_id "
                    "WHERE o.id=commercial_outcome_reviews.outcome_id AND o.task_id=commercial_outcome_reviews.task_id "
                    "AND e.task_id=o.task_id AND e.content_hash=commercial_outcome_reviews.content_hash)",
    }


def create_decoy(org, actor):
    token = issue_token(Principal(actor, org, Role.PRODUCER), expires_minutes=5)
    with httpx.Client(base_url="http://127.0.0.1:8000/api/v1/", timeout=15, trust_env=False,
                      headers={"Authorization": "Bearer " + token}) as client:
        def post(path, expected, **body):
            r = client.post(path, json=body)
            require(r.status_code == expected, "Commercial scoped decoy setup failed")
            return r.json()
        journey = post("journeys", 201, message="I have 1 kg bamboo")["id"]
        post("journeys/" + journey + "/advance", 200, state="INTENT_CONFIRMED", next_action="ignored")
        task = post("work/tasks", 201, journey_id=journey, task_type="SERVICE",
                    title="Synthetic scoped decoy", evidence_required=["PHOTO"])["id"]
        path = "work/tasks/" + task
        for state in ("ACCEPTED", "IN_PROGRESS"):
            post(path + "/state", 200, state=state)
        r = client.post(path + "/evidence", params={"evidence_type": "PHOTO"},
                        files={"file": ("fixture.bin", b"scoped decoy", "application/octet-stream")})
        require(r.status_code == 201, "Decoy evidence creation failed")
        evidence = r.json()["id"]
        outcome = post(path + "/outcomes", 201, outcome_type="SERVICE", evidence_id=evidence)["id"]
        return {"journey": journey, "task": task, "evidence": evidence, "outcome": outcome}


def setup(engine, passwords):
    with engine.begin() as c:
        identity(c)
        for role in ACTORS:
            require(scalar(c, "SELECT count(*) FROM pg_roles WHERE rolname=:r", {"r": role}) == 0,
                    "Restricted role already exists")
        for table in TABLES:
            require(scalar(c, "SELECT NOT relrowsecurity AND NOT relforcerowsecurity FROM pg_class "
                           "WHERE oid=to_regclass(:t)", {"t": "public." + table}), "Existing RLS")
            require(scalar(c, "SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename=:t",
                           {"t": table}) == 0, "Existing policies")
        for role in ACTORS:
            c.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{passwords[role]}' "
                              "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.execute(text(f"GRANT CONNECT ON DATABASE aranya_lab TO {role}"))
            c.execute(text(f"GRANT USAGE ON SCHEMA public TO {role}"))
            for table, condition in predicates(role).items():
                c.execute(text(f"GRANT SELECT ON public.{table} TO {role}"))
                c.execute(text(f"CREATE POLICY {role}_select ON public.{table} FOR SELECT TO {role} USING ({condition})"))
        for table in TABLES:
            c.execute(text(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY"))


def cleanup(engine):
    with engine.begin() as c:
        identity(c)
        for table in TABLES:
            for role in ACTORS:
                c.execute(text(f"DROP POLICY {role}_select ON public.{table}"))
            c.execute(text(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY"))
        for role in ACTORS:
            c.execute(text(f"DROP OWNED BY {role}"))
            c.execute(text(f"DROP ROLE {role}"))
            require(scalar(c, "SELECT count(*) FROM pg_roles WHERE rolname=:r", {"r": role}) == 0,
                    "Role cleanup failed")
        for table in TABLES:
            require(scalar(c, "SELECT NOT relrowsecurity FROM pg_class WHERE oid=to_regclass(:t)",
                           {"t": "public." + table}), "RLS cleanup failed")
            require(scalar(c, "SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename=:t",
                           {"t": table}) == 0, "Policy cleanup failed")


def inspect(c, role, expected, denied_decoys):
    org, actor = ACTORS[role]
    checks = 0

    def check(condition, message):
        nonlocal checks
        require(condition, message)
        checks += 1

    check(tuple(c.execute(text("SELECT current_database(),session_user,current_user")).one()) ==
          ("aranya_lab", role, role), "Not direct restricted login")
    check(scalar(c, "SELECT rolcanlogin AND NOT (rolsuper OR rolbypassrls OR rolcreaterole "
                    "OR rolcreatedb OR rolreplication OR rolinherit) FROM pg_roles WHERE rolname=current_user"),
          "Unsafe role")
    check(scalar(c, "SELECT count(*) FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles "
                    "WHERE rolname=current_user)") == 0, "Role membership found")
    check(scalar(c, "SELECT count(*) FROM pg_class WHERE relowner=(SELECT oid FROM pg_roles "
                    "WHERE rolname=current_user)") == 0, "Runtime owns relations")
    check(scalar(c, "SELECT id FROM public.organizations") == org, "Wrong tenant")
    check(scalar(c, "SELECT id FROM public.users") == actor, "Wrong actor")
    for table, count in zip(TABLES, expected):
        check(scalar(c, f"SELECT count(*) FROM public.{table}") == count, f"Unexpected {table} scope")
    for decoy in denied_decoys:
        for table, col, key in (("journeys", "id", "journey"), ("work_tasks", "id", "task"),
                                ("commercial_task_evidence", "evidence_id", "evidence"),
                                ("evidence_objects", "id", "evidence"),
                                ("work_outcomes", "id", "outcome"),
                                ("commercial_outcome_manifests", "outcome_id", "outcome")):
            check(scalar(c, f"SELECT count(*) FROM public.{table} WHERE {col}=:id",
                         {"id": decoy[key]}) == 0, "Foreign or peer record visible")
    other = next(r for r in ACTORS if r != role)
    forbidden = (
        "SELECT * FROM public.forest_units", "SELECT * FROM public.wildfire_observations",
        "SELECT * FROM public.commercial_task_review_grants",
        "SELECT * FROM public.lots", "SELECT * FROM public.settlements",
        "UPDATE public.users SET active=false WHERE false",
        "UPDATE public.work_tasks SET state='COMPLETED' WHERE false",
        "UPDATE public.commercial_task_evidence SET payload=payload WHERE false",
        "DELETE FROM public.commercial_outcome_reviews WHERE false",
        "INSERT INTO public.commercial_outcome_manifests SELECT * FROM public.commercial_outcome_manifests WHERE false",
        "TRUNCATE public.commercial_outcome_manifests",
        "ALTER TABLE public.work_tasks DISABLE ROW LEVEL SECURITY",
        "SET ROLE aranya_lab", f"SET ROLE {other}",
        "CREATE TABLE public.aranya_commercial_forbidden(id integer)",
    )
    for stmt in forbidden:
        expect_sqlstate(c, stmt, "42501")
        checks += 1
    return checks


def main():
    from .db import engine, RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment == "test"
            and engine.dialect.name == "postgresql", "Disposable commercial lab required")
    check_database(engine, managed=True)
    with engine.begin() as c:
        identity(c)
        require(scalar(c, "SELECT count(*) FROM commercial_journey_scope WHERE owner_id='commercial-native-owner'") == 1,
                "Run native commercial evidence probe first")
    peer = create_decoy("commercial-native-a", "commercial-native-receiver")
    foreign = create_decoy(*ACTORS["aranya_commercial_read_b"])
    # Owner A has three tasks (four objects, two outcomes/reviews, one v2 manifest)
    # from PC-02.4B.2. Owner B has one independently created v2 claim.
    expected = {
        "aranya_commercial_read_a": (1, 1, 1, 1, 3, 4, 4, 2, 1, 2),
        "aranya_commercial_read_b": (1, 1, 1, 1, 1, 1, 1, 1, 1, 0),
    }
    passwords = {role: token_hex(32) for role in ACTORS}
    try:
        setup(engine, passwords)
    except Exception as exc:
        # Do not expose SQL, parameter values or ephemeral role passwords.
        from pathlib import Path
        from traceback import extract_tb
        import re
        state = getattr(getattr(exc, "orig", None), "sqlstate", None)
        print(json.dumps({"commercial_read_setup_failure_type": type(exc).__name__,
                          "frames": [f"{x.name}:{x.lineno}" for x in extract_tb(exc.__traceback__)
                                     if Path(x.filename).name == "commercial_read_login_probe.py"],
                          "sqlstate": state if isinstance(state, str) and re.fullmatch("[0-9A-Z]{5}", state)
                          else None}), flush=True)
        raise RuntimeError("Temporary commercial read role setup failed") from None
    checks = 0
    try:
        for role, (org, actor) in ACTORS.items():
            restricted = create_engine(engine.url.set(username=role, password=passwords[role]),
                                       poolclass=NullPool, hide_parameters=True)
            try:
                with restricted.connect() as c:
                    checks += inspect(c, role, expected[role],
                                      [peer, foreign] if role.endswith("_a") else [peer])
                    c.commit()
                    # Reuse the very same authenticated SQL connection after
                    # a committed identity revocation; no reconnect required.
                    with engine.begin() as owner:
                        identity(owner)
                        owner.execute(text("UPDATE users SET active=false WHERE id=:u"), {"u": actor})
                    try:
                        for table in TABLES[1:]:
                            require(scalar(c, f"SELECT count(*) FROM public.{table}") == 0,
                                    "Revoked actor retained commercial records")
                            checks += 1
                        c.commit()
                    finally:
                        c.rollback()
                        with engine.begin() as owner:
                            identity(owner)
                            owner.execute(text("UPDATE users SET active=true WHERE id=:u"), {"u": actor})
                    require(scalar(c, "SELECT count(*) FROM public.work_tasks") == expected[role][4],
                            "Identity restoration did not restore exact scope")
                    checks += 1
            finally:
                restricted.dispose()
    finally:
        cleanup(engine)
    print(json.dumps({"restricted_commercial_owner_sql_checks": checks,
                      "direct_login_roles": 2, "temporary_rls_tables": len(TABLES),
                      "peer_and_foreign_decoys": True, "same_connection_revocation": True,
                      "reviewer_login_qualified": False, "commercial_writes_qualified": False,
                      "production_authorized": False}, sort_keys=True))


if __name__ == "__main__":
    main()
