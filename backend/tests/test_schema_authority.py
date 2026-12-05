"""Canonical migration and ORM ownership regression; no live database access."""
from pathlib import Path
import importlib.util

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory

from app import db, models
from app.schema_readiness import expected_heads

ROOT = Path(__file__).resolve().parents[2]


def test_compatibility_models_are_identical_mappings():
    assert models.Base is db.Base
    for name in ("OrganizationRecord", "UserRecord", "LotTransitionRecord"):
        original = getattr(db, name)
        assert getattr(models, name) is original
        assert db.Base.metadata.tables[original.__tablename__] is original.__table__


def test_both_cli_configs_resolve_same_canonical_revisions(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    root = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini")))
    backend = ScriptDirectory.from_config(Config(str(ROOT / "backend/alembic.ini")))
    assert Path(root.dir).resolve() == Path(backend.dir).resolve() == ROOT / "backend/alembic"
    assert frozenset(root.get_heads()) == frozenset(backend.get_heads()) == expected_heads()
    assert [r.revision for r in root.walk_revisions()] == [r.revision for r in backend.walk_revisions()]
    assert root.get_bases() == ["0001_aranya_initial"]
    assert "0001_initial" not in {r.revision for r in root.walk_revisions()}


def test_retired_environment_rejects_execution_before_db_access():
    legacy = ROOT / "alembic/env.py"
    spec = importlib.util.spec_from_file_location("retired_root_env", legacy)
    module = importlib.util.module_from_spec(spec)
    with pytest.raises(RuntimeError, match="Legacy root Alembic environment is retired"):
        spec.loader.exec_module(module)
    assert (ROOT / "alembic/versions/0001_initial.py").is_file()
