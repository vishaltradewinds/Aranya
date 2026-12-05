import pytest
from app.runtime_config import load_runtime
from app.intent import understand, IntentType


def lab():
    return {'ARANYA_ENV':'test','ARANYA_INTEGRATED_LAB':'true','ARANYA_SIMULATION':'true',
            'DATABASE_URL':'postgresql+psycopg://aranya_lab:fixture@db/aranya_lab','ARANYA_JWT_SECRET':'x'*40}


def test_lab_requires_migration_gate():
    runtime=load_runtime(lab())
    assert runtime.integrated_lab and runtime.requires_migrations and not runtime.managed
    assert runtime.simulation and not runtime.allow_create_all and 'fixture' not in repr(runtime)
    assert not load_runtime({}).requires_migrations


@pytest.mark.parametrize('change',[{'ARANYA_ENV':'production'},{'ARANYA_ENV':'development'},
    {'ARANYA_SIMULATION':'false'},{'ARANYA_ALLOW_CREATE_ALL':'true'}, {'ARANYA_JWT_SECRET':'short'},
    {'DATABASE_URL':'postgresql+psycopg://aranya_lab:fixture@external/aranya_lab'},
    {'DATABASE_URL':'postgresql+psycopg://aranya_lab:fixture@db/production'},
    {'DATABASE_URL':'postgresql+psycopg://other:fixture@db/aranya_lab'},
    {'DATABASE_URL':'postgresql+psycopg://aranya_lab:fixture@db/aranya_lab?host=external'},
    {'DATABASE_URL':'postgresql://aranya_lab:fixture@db/aranya_lab'},
    {'DATABASE_URL':'sqlite:///lab.db'},{'DATABASE_URL':''}])
def test_unsafe_lab_denied(change):
    with pytest.raises(RuntimeError):load_runtime(lab()|change)


@pytest.mark.parametrize('message,quantity', [('I have 2.5 tonnes bamboo','2.5 tonnes'),('Mujhe 20 tonne bamboo chahiye','20 tonne'),('I have 500kg mahua','500kg'),('I have mahua in 2026',None)])
def test_explicit_quantity_units(message,quantity):
    assert understand(message).quantity==quantity
