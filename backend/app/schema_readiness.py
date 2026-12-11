"""Read-only database connectivity and migration revision gate."""
from pathlib import Path
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text


def expected_heads() -> frozenset[str]:
    directory = Path(__file__).resolve().parent.parent / "alembic"
    return frozenset(ScriptDirectory(str(directory)).get_heads())



# Conservative managed profile: direct non-owner login, no inherited/assumable
# group roles or permanent schema creation. This is not a complete RLS audit.
# PostgreSQL 16: https://www.postgresql.org/docs/16/functions-info.html
_RUNTIME_ROLE_SQL = """
SELECT
    current_user = session_user AND r.rolcanlogin AS direct_login,
    NOT (r.rolsuper OR r.rolbypassrls OR r.rolcreaterole
         OR r.rolcreatedb OR r.rolreplication) AS safe_flags,
    NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_roles other
        WHERE other.oid <> r.oid
          AND pg_catalog.pg_has_role(r.oid, other.oid, 'MEMBER')
    ) AS no_role_membership,
    NOT pg_catalog.has_database_privilege(current_database(), 'CREATE')
        AS no_database_create,
    NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_namespace n
        WHERE n.nspname NOT LIKE 'pg_temp_%'
          AND n.nspname NOT LIKE 'pg_toast_temp_%'
          AND (n.nspowner = r.oid OR pg_catalog.has_schema_privilege(n.oid, 'CREATE'))
    ) AS no_schema_create_or_ownership,
    NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
        WHERE c.relowner=r.oid AND n.nspname NOT LIKE 'pg_temp_%'
          AND n.nspname NOT LIKE 'pg_toast_temp_%'
    ) AS no_relation_ownership,
    NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_proc p
        WHERE p.proowner=r.oid
    ) AS no_routine_ownership,
    NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_database d
        WHERE d.datname=current_database() AND d.datdba=r.oid
    ) AS no_database_ownership
FROM pg_catalog.pg_roles r WHERE r.rolname=current_user
"""
_ROLE_CHECKS = (
    'direct_login', 'safe_flags', 'no_role_membership', 'no_database_create',
    'no_schema_create_or_ownership', 'no_relation_ownership',
    'no_routine_ownership', 'no_database_ownership',
)


def check_runtime_role(connection) -> None:
    """Fail closed; never emit account names, credentials or catalog contents."""
    if connection.dialect.name != 'postgresql':
        raise RuntimeError('Managed runtime requires PostgreSQL role assurance')
    result = connection.execute(text(_RUNTIME_ROLE_SQL)).mappings().one_or_none()
    if result is None or any(result.get(key) is not True for key in _ROLE_CHECKS):
        raise RuntimeError('Managed runtime database role is not permitted')


def check_database(engine, *, managed: bool, require_restricted_role: bool = False) -> None:
    expected = expected_heads() if managed else frozenset()
    if managed and not expected:
        raise RuntimeError("No migration revisions packaged")
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
        if require_restricted_role:
            check_runtime_role(connection)
        if managed:
            current = frozenset(MigrationContext.configure(connection).get_current_heads())
            if current != expected:
                raise RuntimeError("Database migration revision mismatch")
