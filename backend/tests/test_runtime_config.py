import pytest
from app.runtime_config import load_runtime


def managed():
    return {"ARANYA_ENV": "production", "ARANYA_APPLICATION_DOMAIN": "forest", "DATABASE_URL": "postgresql+psycopg://user:dummy@db/aranya?sslmode=verify-full&sslrootcert=/run/secrets/db-ca.pem&gssencmode=disable&connect_timeout=5", "ARANYA_JWT_SECRET": "x" * 40, "ARANYA_ALLOWED_ORIGINS": "https://example.invalid", "ARANYA_FOREST_IDENTITY_ISSUER": "https://forest-issuer.example.test", "ARANYA_FOREST_IDENTITY_VERIFY_KEYS": "{\"forest-k1\":\"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\"}"}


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

def test_managed_forest_requires_valid_public_trust_snapshot():
    env=managed()
    for key in ("ARANYA_FOREST_IDENTITY_ISSUER","ARANYA_FOREST_IDENTITY_VERIFY_KEYS"):
        missing=env.copy()
        del missing[key]
        with pytest.raises(RuntimeError,match="trust snapshot"):
            load_runtime(missing)
    invalid=[
        ("http://forest-issuer.example.test",env["ARANYA_FOREST_IDENTITY_VERIFY_KEYS"]),
        ("https://localhost",env["ARANYA_FOREST_IDENTITY_VERIFY_KEYS"]),
        (env["ARANYA_FOREST_IDENTITY_ISSUER"],'{"bad key":"'+"a"*64+'"}'),
        (env["ARANYA_FOREST_IDENTITY_ISSUER"],'{"forest-k1":"'+"a"*64+'","forest-k2":"'+"a"*64+'"}'),
    ]
    for issuer,keys in invalid:
        with pytest.raises(RuntimeError,match="trust snapshot"):
            load_runtime(env | {"ARANYA_FOREST_IDENTITY_ISSUER":issuer,
                                "ARANYA_FOREST_IDENTITY_VERIFY_KEYS":keys})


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


@pytest.mark.parametrize("mode", ["development","test","staging"])
def test_release_gate_keeps_nonproduction_qualification_available(mode):
    from app.runtime_config import require_release_authority
    config=load_runtime(managed() | {"ARANYA_ENV":mode})
    require_release_authority(config)


def test_production_configuration_does_not_confer_release_authority():
    from app.runtime_config import require_release_authority
    config=load_runtime(managed() | {"ARANYA_RELEASE_APPROVED":"true"})
    with pytest.raises(RuntimeError,match="Production release HOLD"):
        require_release_authority(config)


def test_production_application_import_refuses_startup():
    import os
    import subprocess
    import sys
    from pathlib import Path
    env={**os.environ,**managed(),"ARANYA_INTEGRATED_LAB":"false",
         "ARANYA_SIMULATION":"false","ARANYA_ALLOW_CREATE_ALL":"false",
         "ARANYA_RELEASE_APPROVED":"true"}
    result=subprocess.run([sys.executable,"-c","import app.main"],
                          cwd=Path(__file__).resolve().parent.parent,
                          env=env,capture_output=True,text=True,timeout=15)
    assert result.returncode!=0
    assert "Production release HOLD" in result.stderr
    assert "user:dummy" not in result.stderr


@pytest.mark.parametrize("mutation", [
    lambda s:s.split("?")[0],
    lambda s:s.replace("verify-full","require"),
    lambda s:s.replace("verify-full","verify-ca"),
    lambda s:s.replace("verify-full","disable"),
    lambda s:s.replace("/run/secrets/db-ca.pem","relative.pem"),
    lambda s:s.replace("/run/secrets/db-ca.pem","/run/../tmp/ca.pem"),
    lambda s:s.replace("gssencmode=disable","gssencmode=prefer"),
    lambda s:s.replace("connect_timeout=5","connect_timeout=0"),
    lambda s:s+"&hostaddr=127.0.0.1",
    lambda s:s+"&service=other",
    lambda s:s+"&sslmode=disable",
    lambda s:s.replace("user:dummy@",""),
])
def test_managed_tls_rejects_unsafe_parameters(mutation):
    env=managed()
    env["DATABASE_URL"]=mutation(env["DATABASE_URL"])
    with pytest.raises(RuntimeError,match="verified database TLS"):
        load_runtime(env)


@pytest.mark.parametrize("domain,forest,economy", [
    ("forest", True, False), ("economy", False, True), ("combined_lab", True, True),
])
def test_application_domain_flags(domain, forest, economy):
    c=load_runtime({"ARANYA_APPLICATION_DOMAIN":domain})
    assert c.forest_enabled is forest and c.economy_enabled is economy

@pytest.mark.parametrize("domain", ["", "all", "FOREST", "combined_lab"])
def test_managed_requires_explicit_single_domain(domain):
    with pytest.raises(RuntimeError):
        load_runtime(managed() | {"ARANYA_APPLICATION_DOMAIN":domain})

def test_missing_managed_domain():
    env=managed()
    del env["ARANYA_APPLICATION_DOMAIN"]
    with pytest.raises(RuntimeError,match="application domain"):
        load_runtime(env)

def test_combined_requires_simulation():
    with pytest.raises(RuntimeError,match="laboratory only"):
        load_runtime({"ARANYA_SIMULATION":"false"})

def test_integrated_lab_requires_combined_profile():
    env={"ARANYA_ENV":"test","ARANYA_INTEGRATED_LAB":"true",
         "DATABASE_URL":"postgresql+psycopg://aranya_lab:fixture@db/aranya_lab",
         "ARANYA_JWT_SECRET":"x"*40,"ARANYA_APPLICATION_DOMAIN":"forest"}
    with pytest.raises(RuntimeError,match="combined laboratory domain"):
        load_runtime(env)


def lab_mediation_env():
    return {"ARANYA_ENV":"test","ARANYA_INTEGRATED_LAB":"true",
        "ARANYA_SIMULATION":"true","ARANYA_APPLICATION_DOMAIN":"combined_lab",
        "DATABASE_URL":"postgresql+psycopg://aranya_lab:fixture@db/aranya_lab",
        "ARANYA_JWT_SECRET":"x"*40,"ARANYA_LAB_COMMERCIAL_MEDIATION":"true",
        "ARANYA_LAB_COMMERCIAL_WRITER_A":"a"*64,"ARANYA_LAB_COMMERCIAL_WRITER_B":"b"*64}

def test_commercial_mediation_fixture_configuration():
    config=load_runtime(lab_mediation_env())
    assert config.commercial_writer_passwords==("a"*64,"b"*64)
    assert "a"*64 not in repr(config) and "b"*64 not in repr(config)
    assert load_runtime({}).commercial_writer_passwords is None

@pytest.mark.parametrize("change",[
    {"ARANYA_LAB_COMMERCIAL_WRITER_A":""},
    {"ARANYA_LAB_COMMERCIAL_WRITER_B":"a"*64},
    {"ARANYA_LAB_COMMERCIAL_WRITER_A":"invalid"},
    {"ARANYA_LAB_COMMERCIAL_MEDIATION":"false"},
    {"ARANYA_INTEGRATED_LAB":"false"},
    {"ARANYA_ENV":"development"},
])
def test_commercial_mediation_rejects_unsafe_profile(change):
    with pytest.raises(RuntimeError):
        load_runtime(lab_mediation_env() | change)


def test_review_mediation_configuration():
    env=lab_mediation_env() | {"ARANYA_LAB_REVIEW_MEDIATION":"true",
        "ARANYA_LAB_REVIEW_WRITER_B":"c"*64,"ARANYA_LAB_REVIEW_WRITER_A":"d"*64}
    c=load_runtime(env)
    assert c.commercial_review_passwords==("c"*64,"d"*64)
    assert "c"*64 not in repr(c) and "d"*64 not in repr(c)
    for change in ({"ARANYA_LAB_REVIEW_WRITER_A":"c"*64},
                   {"ARANYA_LAB_REVIEW_WRITER_A":"a"*64},
                   {"ARANYA_LAB_REVIEW_MEDIATION":"false"},
                   {"ARANYA_LAB_REVIEW_WRITER_B":""}):
        with pytest.raises(RuntimeError):
            load_runtime(env | change)
    with pytest.raises(RuntimeError):
        load_runtime(managed() | {"ARANYA_LAB_REVIEW_MEDIATION":"true",
            "ARANYA_LAB_REVIEW_WRITER_B":"c"*64,"ARANYA_LAB_REVIEW_WRITER_A":"d"*64})


def test_handover_mediation_configuration():
    env=lab_mediation_env() | {
        "ARANYA_LAB_REVIEW_MEDIATION":"true","ARANYA_LAB_REVIEW_WRITER_B":"c"*64,
        "ARANYA_LAB_REVIEW_WRITER_A":"d"*64,"ARANYA_LAB_HANDOVER_MEDIATION":"true",
        "ARANYA_LAB_HANDOVER_RECIPIENT":"e"*64,"ARANYA_LAB_HANDOVER_FOREIGN":"f"*64}
    cfg=load_runtime(env)
    assert cfg.commercial_handover_passwords==("e"*64,"f"*64)
    assert "e"*64 not in repr(cfg) and "f"*64 not in repr(cfg)
    for change in (
        {"ARANYA_LAB_HANDOVER_FOREIGN":"e"*64},
        {"ARANYA_LAB_HANDOVER_FOREIGN":"a"*64},
        {"ARANYA_LAB_HANDOVER_FOREIGN":"c"*64},
        {"ARANYA_LAB_HANDOVER_MEDIATION":"false"},
        {"ARANYA_LAB_HANDOVER_RECIPIENT":""},
        {"ARANYA_LAB_HANDOVER_FOREIGN":"invalid"},
    ):
        with pytest.raises(RuntimeError):
            load_runtime(env | change)
    with pytest.raises(RuntimeError):
        load_runtime(managed() | {"ARANYA_LAB_HANDOVER_MEDIATION":"true",
            "ARANYA_LAB_HANDOVER_RECIPIENT":"e"*64,"ARANYA_LAB_HANDOVER_FOREIGN":"f"*64})
