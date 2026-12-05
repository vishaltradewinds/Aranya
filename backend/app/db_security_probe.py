"""Rollback-only native PostgreSQL tenant/read privilege and locking acceptance.

This is a disposable lab proof, not runtime RLS installation or a release migration.
"""
import json
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

ROLES = ('aranya_probe_a', 'aranya_probe_b')
TENANTS = ('synthetic-lab', 'synthetic-security-probe')
# Indirect evidence ownership is derived from its canonical parent, not payload claims.
PREDICATES = {
    'organizations': 'id = {tenant}',
    'forest_units': 'organization_id = {tenant}',
    'virtual_device_keys': 'organization_id = {tenant}',
    'wildfire_observations': 'organization_id = {tenant}',
    'virtual_signed_events': 'EXISTS (SELECT 1 FROM public.virtual_device_keys k WHERE k.id = virtual_signed_events.key_id AND k.organization_id = {tenant})',
    'wildfire_review_decisions': 'EXISTS (SELECT 1 FROM public.wildfire_observations o WHERE o.id = wildfire_review_decisions.observation_id AND o.organization_id = {tenant})',
}
COUNTS = ((1, 1, 3, 3, 6, 3), (1, 1, 0, 0, 0, 0))


def require(value, message):
    if not value:
        raise RuntimeError(message)


def scalar(c, sql, params=None):
    return c.execute(text(sql), params or {}).scalar_one()


def identity(c):
    require(tuple(c.execute(text('SELECT current_database(),current_user,session_user')).one()) ==
            ('aranya_lab', 'aranya_lab', 'aranya_lab'), 'Wrong lab database identity')
    require(160000 <= int(scalar(c, 'SHOW server_version_num')) < 170000, 'PostgreSQL 16 required')


def expect_sqlstate(c, sql, expected):
    """Recover from expected PostgreSQL errors using a real savepoint."""
    savepoint = c.begin_nested()
    try:
        c.execute(text(sql))
    except DBAPIError as exc:
        savepoint.rollback()
        require(getattr(exc.orig, 'sqlstate', None) == expected, 'Unexpected database rejection')
    else:
        savepoint.rollback()
        raise RuntimeError('Forbidden SQL unexpectedly succeeded')


def probe_roles(engine):
    checks = 0
    with engine.connect() as c:
        transaction = c.begin()
        try:
            identity(c)
            # Refuse to overwrite existing roles, policies, or tenant records.
            require(scalar(c, "SELECT count(*) FROM pg_roles WHERE rolname IN ('aranya_probe_a','aranya_probe_b')") == 0, 'Probe roles already exist')
            for table in PREDICATES:
                require(scalar(c, 'SELECT NOT relrowsecurity FROM pg_class WHERE oid=to_regclass(:table)', {'table':'public.'+table}), 'Existing RLS must not be replaced')
                require(scalar(c, "SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename=:table", {'table':table}) == 0, 'Existing policies must not be replaced')
            require(scalar(c, 'SELECT count(*) FROM public.organizations') == 1, 'Unexpected fixture organizations')
            c.execute(text("INSERT INTO public.organizations(id,name,org_type,created_at) VALUES (:org,'Synthetic security probe','FOREST_DEPARTMENT',now())"), {'org':TENANTS[1]})
            c.execute(text("INSERT INTO public.forest_units(organization_id,id,name,kind,active) VALUES (:org,'synthetic-beat','Other synthetic beat','BEAT',true)"), {'org':TENANTS[1]})
            for role in ROLES:
                c.execute(text(f'CREATE ROLE {role} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS'))
                c.execute(text(f'GRANT USAGE ON SCHEMA public TO {role}'))
                for table in PREDICATES:
                    c.execute(text(f'GRANT SELECT ON public.{table} TO {role}'))
            for table, predicate in PREDICATES.items():
                c.execute(text(f'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY'))
                for role, tenant in zip(ROLES, TENANTS):
                    # Role names and tenant literals are closed module constants.
                    clause = predicate.format(tenant="'"+tenant+"'")
                    c.execute(text(f'CREATE POLICY {role}_read ON public.{table} FOR SELECT TO {role} USING ({clause})'))
            for role, tenant, counts in zip(ROLES, TENANTS, COUNTS):
                c.execute(text(f'SET LOCAL ROLE {role}'))
                require(scalar(c,'SELECT current_user') == role, 'Role not applied')
                require(scalar(c, 'SELECT NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolcanlogin) FROM pg_roles WHERE rolname=current_user'), 'Unsafe probe role')
                checks += 2
                for table, expected in zip(PREDICATES, counts):
                    require(scalar(c, f'SELECT count(*) FROM public.{table}') == expected, 'Tenant evidence visibility mismatch')
                    checks += 1
                require(scalar(c, 'SELECT organization_id FROM public.forest_units WHERE id=:unit', {'unit':'synthetic-beat'}) == tenant, 'Cross-tenant unit collision')
                checks += 1
                for sql in (
                    'SELECT * FROM public.users',
                    'UPDATE public.virtual_signed_events SET payload_sha256=payload_sha256 WHERE false',
                    'DELETE FROM public.virtual_signed_events WHERE false',
                    'INSERT INTO public.virtual_signed_events SELECT * FROM public.virtual_signed_events WHERE false',
                    'TRUNCATE public.virtual_signed_events',
                    'UPDATE public.wildfire_review_decisions SET reason=reason WHERE false',
                    'DELETE FROM public.wildfire_review_decisions WHERE false',
                    'UPDATE public.forest_asu_set_grants SET active=false WHERE false',
                    'ALTER TABLE public.virtual_signed_events DISABLE ROW LEVEL SECURITY',
                ):
                    expect_sqlstate(c,sql,'42501')
                    checks += 1
                c.execute(text('RESET ROLE'))
        finally:
            transaction.rollback()
    with engine.connect() as c:
        identity(c)
        require(scalar(c, "SELECT count(*) FROM pg_roles WHERE rolname IN ('aranya_probe_a','aranya_probe_b')") == 0, 'Probe role cleanup failed')
        require(scalar(c, 'SELECT count(*) FROM public.organizations') == 1, 'Probe tenant cleanup failed')
        require(scalar(c, 'SELECT count(*) FROM public.virtual_signed_events') == 6, 'Evidence count changed')
        require(scalar(c, "SELECT count(*) FROM pg_policies WHERE policyname IN ('aranya_probe_a_read','aranya_probe_b_read')") == 0, 'Probe policy cleanup failed')
        for table in PREDICATES:
            require(scalar(c, 'SELECT NOT relrowsecurity FROM pg_class WHERE oid=to_regclass(:table)', {'table':'public.'+table}), 'RLS state changed')
        checks += 4 + len(PREDICATES)
    return checks


def probe_grant_lock(engine):
    grant = "organization_id='synthetic-lab' AND unit_id='synthetic-beat' AND set_id='asu-01' AND user_id='field'"
    with engine.connect() as holder, engine.connect() as contender:
        with holder.begin():
            identity(holder)
            require(scalar(holder, 'SELECT active FROM public.forest_asu_set_grants WHERE '+grant+' FOR SHARE') is True, 'Expected active field grant')
            with contender.begin():
                identity(contender)
                contender.execute(text("SET LOCAL lock_timeout='500ms'"))
                expect_sqlstate(contender,'UPDATE public.forest_asu_set_grants SET active=false WHERE '+grant,'55P03')
        tx=contender.begin()
        try:
            require(contender.execute(text('UPDATE public.forest_asu_set_grants SET active=false WHERE '+grant)).rowcount == 1, 'Grant update after lock release failed')
            require(scalar(contender,'SELECT active FROM public.forest_asu_set_grants WHERE '+grant) is False, 'Grant update not visible')
        finally:
            tx.rollback()
        require(scalar(holder,'SELECT active FROM public.forest_asu_set_grants WHERE '+grant) is True, 'Grant cleanup failed')
    return 4


def main():
    from .db import engine, RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test' and engine.dialect.name=='postgresql', 'Disposable integrated lab required')
    check_database(engine, managed=True)
    print(json.dumps({'native_tenant_read_checks':probe_roles(engine), 'native_grant_lock_checks':probe_grant_lock(engine),
                      'runtime_rls_installed':False, 'synthetic':True}, sort_keys=True))


if __name__ == '__main__':
    main()
