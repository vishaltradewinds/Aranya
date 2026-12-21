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

        config_path = Path("alembic.ini")
        if not config_path.is_file():
            return {"status": "unavailable", "reason": "alembic.ini not found in working directory"}
        config = Config(str(config_path))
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
        schemas = ["public"]
    orm_tables = sorted(metadata.tables)
    database_tables: dict[str, Any] = {}
    for schema in schemas:
        for table in sorted(inspector.get_table_names(schema=schema)):
            key = f"{schema}.{table}" if schema else table
            database_tables[key] = _constraint_rows(inspector, table, schema)

    report: dict[str, Any] = {
        "contract": "ARANYA-READ-ONLY-SCHEMA-INVENTORY/1",
        "database_dialect": engine.dialect.name,
        "orm_table_names": orm_tables,
        "orm_table_count": len(orm_tables),
        "database_tables": database_tables,
        "database_table_count": len(database_tables),
        "orm_tables_missing_from_database": sorted(
            set(orm_tables) - {name.split(".", 1)[-1] for name in database_tables}
        ),
        "database_tables_missing_from_orm": sorted(
            {name.split(".", 1)[-1] for name in database_tables} - set(orm_tables)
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
                    SELECT n.nspname AS schema_name, c.relname AS table_name,
                           c.relrowsecurity AS rls_enabled,
                           c.relforcerowsecurity AS rls_forced
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE c.relkind IN ('r', 'p')
                      AND n.nspname NOT IN ('pg_catalog', 'information_schema')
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
        report["rls"] = {
            "status": "catalog_read",
            "relations": [dict(row) for row in rows],
            "policies": [dict(row) for row in policies],
        }
    return report


def main() -> int:
    from app.db import Base, engine

    result = inventory(engine, Base.metadata)
    print(json.dumps(result, indent=2, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
