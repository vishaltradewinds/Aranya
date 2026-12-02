"""Read-only database connectivity and migration revision gate."""
from pathlib import Path
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text


def expected_heads() -> frozenset[str]:
    directory = Path(__file__).resolve().parent.parent / "alembic"
    return frozenset(ScriptDirectory(str(directory)).get_heads())


def check_database(engine, *, managed: bool) -> None:
    expected = expected_heads() if managed else frozenset()
    if managed and not expected:
        raise RuntimeError("No migration revisions packaged")
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
        if managed:
            current = frozenset(MigrationContext.configure(connection).get_current_heads())
            if current != expected:
                raise RuntimeError("Database migration revision mismatch")
