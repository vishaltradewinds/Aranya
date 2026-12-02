import pytest
from app.runtime_config import load_runtime


def managed():
    return {"ARANYA_ENV": "production", "DATABASE_URL": "postgresql+psycopg://user:dummy@db/aranya", "ARANYA_JWT_SECRET": "x" * 40, "ARANYA_ALLOWED_ORIGINS": "https://example.invalid"}


def test_development_defaults():
    c = load_runtime({})
    assert c.environment == "development" and not c.managed
    assert c.database_url.startswith("sqlite:") and c.simulation


def test_production():
    c = load_runtime(managed())
    assert c.managed and not c.simulation and not c.allow_create_all
    assert "dummy" not in repr(c)


def test_staging():
    env = managed() | {"ARANYA_ENV": "staging"}
    assert load_runtime(env).simulation


@pytest.mark.parametrize("key,value", [
    ("ARANYA_ENV", "prod"), ("DATABASE_URL", ""),
    ("DATABASE_URL", "sqlite:///test.db"), ("DATABASE_URL", "postgresql://db/aranya"),
    ("DATABASE_URL", "postgresql+psycopg:///aranya"), ("DATABASE_URL", "postgresql+psycopg://db"),
    ("ARANYA_ALLOW_CREATE_ALL", "true"), ("ARANYA_ALLOW_CREATE_ALL", "yes"),
    ("ARANYA_SIMULATION", "true"), ("ARANYA_SIMULATION", "1"),
    ("ARANYA_JWT_SECRET", "short"), ("ARANYA_ALLOWED_ORIGINS", ""),
    ("ARANYA_ALLOWED_ORIGINS", "*"), ("ARANYA_ALLOWED_ORIGINS", "http://example.invalid"),
    ("ARANYA_ALLOWED_ORIGINS", "https://example.invalid/path"),
    ("ARANYA_ALLOWED_ORIGINS", "https://user:pass@example.invalid"),
    ("ARANYA_ALLOWED_ORIGINS", "https://example.invalid,*"),
])
def test_reject_unsafe_configuration(key, value):
    with pytest.raises(RuntimeError):
        load_runtime(managed() | {key: value})


@pytest.mark.parametrize("key", ["DATABASE_URL", "ARANYA_JWT_SECRET", "ARANYA_ALLOWED_ORIGINS"])
def test_missing_managed_setting(key):
    env = managed()
    del env[key]
    with pytest.raises(RuntimeError):
        load_runtime(env)


def test_staging_cannot_enable_live_mode():
    with pytest.raises(RuntimeError):
        load_runtime(managed() | {"ARANYA_ENV": "staging", "ARANYA_SIMULATION": "false"})
