"""Read-only ORM, Alembic, and PostgreSQL catalog inventory.

Run from backend/ with the application's normal database environment configured:
    python -m app.schema_inventory

This module never creates, alters, or writes database objects. It does not infer
tenant ownership from names; the report is an evidence-gathering baseline for
manual ownership and policy classification.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


def _constraint_rows(inspector: Any, table: str, schema: str | None) -> dict[str, Any]:
    return {
        "columns": [
            {
                "name": column["name"],
                "type": str(column["type"]),
                "nullable": bool(column.get("nullable", True)),
                "default_present": column.get("default") is not None,
                "primary_key_position": column.get("primary_key", 0),
            }
            for column in inspector.get_columns(table, schema=schema)
        ],
        "primary_key": inspector.get_pk_constraint(table, schema=schema),
        "foreign_keys": inspector.get_foreign_keys(table, schema=schema),
        "unique_constraints": inspector.get_unique_constraints(table, schema=schema),
        "indexes": inspector.get_indexes(table, schema=schema),
        "check_constraints": inspector.get_check_constraints(table, schema=schema),
    }


def _migration_inventory() -> dict[str, Any]:
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        backend_root = Path(__file__).resolve().parents[1]
        candidates = (backend_root / "alembic.ini", Path.cwd() / "alembic.ini")
        config_path = next((candidate for candidate in candidates if candidate.is_file()), None)
        if config_path is None:
            return {"status": "unavailable", "reason": "alembic.ini not found at backend root or working directory"}
        config = Config(str(config_path))
        config.set_main_option("script_location", str((config_path.parent / "alembic").resolve()))
        scripts = ScriptDirectory.from_config(config)
        revisions = []
        for revision in scripts.walk_revisions():
            revisions.append(
                {
                    "revision": revision.revision,
                    "down_revision": revision.down_revision,
                    "branch_labels": sorted(revision.branch_labels or ()),
                    "depends_on": revision.dependencies,
                    "path": str(Path(revision.path).as_posix()),
                }
            )
        return {"status": "read", "heads": sorted(scripts.get_heads()), "revisions": revisions}
    except Exception as exc:  # inventory must report failure without hiding partial catalog data
        return {"status": "error", "error_type": type(exc).__name__}


def inventory(engine: Engine, metadata: Any) -> dict[str, Any]:
    inspector = inspect(engine)
    schemas = [None]
    if engine.dialect.name == "postgresql":
        schemas = sorted(
            schema for schema in inspector.get_schema_names()
            if schema != "information_schema"
            and not schema.startswith("pg_")
        )
    default_schema = inspector.default_schema_name
    orm_tables = sorted(
        f"{table.schema}.{table.name}" if table.schema else table.name
        for table in metadata.tables.values()
    )
    database_tables: dict[str, Any] = {}
    database_views: dict[str, Any] = {}
    database_materialized_views: dict[str, Any] = {}
    database_sequences: dict[str, Any] = {}
    for schema in schemas:
        for table in sorted(inspector.get_table_names(schema=schema)):
            key = table if schema == default_schema else f"{schema}.{table}"
            database_tables[key] = _constraint_rows(inspector, table, schema)
        for view in sorted(inspector.get_view_names(schema=schema)):
            key = view if schema == default_schema else f"{schema}.{view}"
            database_views[key] = inspector.get_view_definition(view, schema=schema)
        if engine.dialect.name == "postgresql":
            for view in sorted(inspector.get_materialized_view_names(schema=schema)):
                key = view if schema == default_schema else f"{schema}.{view}"
                database_materialized_views[key] = inspector.get_view_definition(view, schema=schema)
            for sequence in sorted(inspector.get_sequence_names(schema=schema)):
                key = sequence if schema == default_schema else f"{schema}.{sequence}"
                database_sequences[key] = inspector.get_sequence(sequence, schema=schema)

    report: dict[str, Any] = {
        "contract": "ARANYA-READ-ONLY-SCHEMA-INVENTORY/1",
        "database_dialect": engine.dialect.name,
        "orm_table_names": orm_tables,
        "orm_table_count": len(orm_tables),
        "database_tables": database_tables,
        "database_table_count": len(database_tables),
        "database_views": database_views,
        "database_materialized_views": database_materialized_views,
        "database_sequences": database_sequences,
        "orm_tables_missing_from_database": sorted(
            set(orm_tables) - set(database_tables)
        ),
        "database_tables_missing_from_orm": sorted(
            set(database_tables) - set(orm_tables)
        ),
        "alembic": _migration_inventory(),
        "rls": {"status": "not_applicable"},
    }

    if engine.dialect.name == "postgresql":
        with engine.connect() as connection:
            report["database_identity"] = dict(
                connection.execute(
                    text("SELECT current_database() AS database, current_user AS current_user, "
                         "session_user AS session_user")
                ).mappings().one()
            )
            rows = connection.execute(
                text("""
                    SELECT n.nspname AS schema_name, c.relname AS relation_name,
                           c.relkind AS relation_kind, pg_get_userbyid(c.relowner) AS owner,
                           c.relrowsecurity AS rls_enabled,
                           c.relforcerowsecurity AS rls_forced,
                           c.relpersistence AS persistence,
                           c.relispartition AS is_partition,
                           pg_get_expr(c.relpartbound, c.oid, true) AS partition_bound
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f')
                      AND n.nspname NOT IN ('pg_catalog', 'information_schema')
                      AND n.nspname NOT LIKE 'pg_toast%'
                    ORDER BY n.nspname, c.relname
                """)
            ).mappings().all()
            policies = connection.execute(
                text("""
                    SELECT schemaname, tablename, policyname, permissive,
                           roles, cmd, qual, with_check
                    FROM pg_policies
                    ORDER BY schemaname, tablename, policyname
                """)
            ).mappings().all()
            triggers = connection.execute(
                text("""
                    SELECT n.nspname AS schema_name, c.relname AS table_name,
                           t.tgname AS trigger_name, pg_get_triggerdef(t.oid, true) AS definition,
                           t.tgenabled AS enabled
                    FROM pg_trigger t
                    JOIN pg_class c ON c.oid = t.tgrelid
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE NOT t.tgisinternal
                      AND n.nspname NOT IN ('pg_catalog', 'information_schema')
                    ORDER BY n.nspname, c.relname, t.tgname
                """)
            ).mappings().all()
            functions = connection.execute(
                text("""
                    SELECT n.nspname AS schema_name, p.proname AS function_name,
                           pg_get_userbyid(p.proowner) AS owner, p.prosecdef AS security_definer,
                           p.proconfig AS function_settings,
                           pg_get_function_identity_arguments(p.oid) AS identity_arguments
                    FROM pg_proc p
                    JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
                      AND n.nspname NOT LIKE 'pg_toast%'
                    ORDER BY n.nspname, p.proname, identity_arguments
                """)
            ).mappings().all()
            extensions = connection.execute(
                text("""
                    SELECT e.extname AS extension_name, e.extversion AS version,
                           n.nspname AS schema_name
                    FROM pg_extension e
                    JOIN pg_namespace n ON n.oid = e.extnamespace
                    ORDER BY e.extname
                """)
            ).mappings().all()
            grants = connection.execute(
                text("""
                    SELECT table_schema, table_name, grantee, privilege_type, is_grantable
                    FROM information_schema.role_table_grants
                    WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
                    ORDER BY table_schema, table_name, grantee, privilege_type
                """)
            ).mappings().all()
            memberships = connection.execute(
                text("""
                    SELECT member.rolname AS member_role, parent.rolname AS granted_role,
                           m.admin_option, m.inherit_option, m.set_option
                    FROM pg_auth_members m
                    JOIN pg_roles parent ON parent.oid = m.roleid
                    JOIN pg_roles member ON member.oid = m.member
                    ORDER BY member.rolname, parent.rolname
                """)
            ).mappings().all()
            role_attributes = connection.execute(
                text("""
                    SELECT rolname, rolsuper, rolinherit, rolcreaterole, rolcreatedb,
                           rolcanlogin, rolreplication, rolbypassrls, rolconnlimit,
                           rolvaliduntil
                    FROM pg_roles ORDER BY rolname
                """)
            ).mappings().all()
            column_grants = connection.execute(
                text("""
                    SELECT table_schema, table_name, column_name, grantee,
                           privilege_type, is_grantable
                    FROM information_schema.column_privileges
                    WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
                    ORDER BY table_schema, table_name, column_name, grantee, privilege_type
                """)
            ).mappings().all()
            default_privileges = connection.execute(
                text("""
                    SELECT n.nspname AS schema_name, pg_get_userbyid(d.defaclrole) AS owner_role,
                           d.defaclobjtype AS object_type, d.defaclacl AS privileges
                    FROM pg_default_acl d
                    JOIN pg_namespace n ON n.oid = d.defaclnamespace
                    ORDER BY n.nspname, owner_role, d.defaclobjtype
                """)
            ).mappings().all()
        report["rls"] = {
            "status": "catalog_read",
            "relations": [dict(row) for row in rows],
            "policies": [dict(row) for row in policies],
        }
        report["database_objects"] = {
            "triggers": [dict(row) for row in triggers],
            "functions": [dict(row) for row in functions],
            "extensions": [dict(row) for row in extensions],
            "table_grants": [dict(row) for row in grants],
            "role_memberships": [dict(row) for row in memberships],
            "role_attributes": [dict(row) for row in role_attributes],
            "column_grants": [dict(row) for row in column_grants],
            "default_privileges": [dict(row) for row in default_privileges],
        }
    return report


def main() -> int:
    from app.db import Base, engine

    result = inventory(engine, Base.metadata)
    print(json.dumps(result, indent=2, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
