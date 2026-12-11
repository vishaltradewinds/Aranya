import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from test_lab_demo import empty
from app.lab_demo import seed_empty


@pytest.fixture
def protected(empty):
    with empty.begin() as c:
        seed_empty(c)
        c.execute(text("INSERT INTO virtual_device_keys(id,organization_id,unit_id,actor_id,device,public_key_hex,active,set_id) VALUES ('key','synthetic-lab','synthetic-beat','field','camera-01',:pub,false,'asu-01')"),{'pub':'a'*64})
        c.execute(text("INSERT INTO wildfire_observations VALUES ('obs','synthetic-lab','synthetic-beat','field','signed:key:run:1','SMOKE','time','time','synthetic',:hash,true)"),{'hash':'b'*64})
        c.execute(text("INSERT INTO wildfire_observations VALUES ('other','synthetic-lab','synthetic-beat','field','different','SMOKE','time','time','synthetic',:hash,true)"),{'hash':'b'*64})
        c.execute(text("INSERT INTO virtual_signed_events(key_id,run,sequence,payload_hex,signature_hex,payload_sha256,received_at) VALUES ('key','run',1,'aa',:sig,:hash,'time')"),{'sig':'c'*128,'hash':'d'*64})
        c.execute(text("INSERT INTO wildfire_review_decisions VALUES ('obs','reviewer','DISMISSED','synthetic',:hash,'time')"),{'hash':'b'*64})
        c.execute(text("INSERT INTO forest_deployment_dossiers VALUES ('synthetic-lab','synthetic-beat','dossier','field','req','{}',:hash,'time',NULL)"),{'hash':'e'*64})
        c.execute(text("INSERT INTO forest_dossier_reviews VALUES ('synthetic-lab','synthetic-beat','dossier','reviewer',:hash,'RETURN_FOR_CORRECTION','synthetic','time')"),{'hash':'e'*64})
    return empty


@pytest.mark.parametrize('sql', [
    "UPDATE wildfire_observations SET note='changed'",
    'DELETE FROM wildfire_observations',
    "UPDATE wildfire_review_decisions SET reason='changed'",
    'DELETE FROM wildfire_review_decisions',
    "UPDATE forest_dossier_reviews SET reason='changed'",
    'DELETE FROM forest_dossier_reviews',
    "UPDATE virtual_signed_events SET payload_hex='bb'",
    "UPDATE virtual_signed_events SET received_at='changed'",
    "UPDATE virtual_signed_events SET observation_id='other'",
    'DELETE FROM virtual_signed_events',
    "UPDATE forest_deployment_dossiers SET payload='changed'",
    'DELETE FROM forest_deployment_dossiers',
    "UPDATE virtual_device_keys SET actor_id='reviewer'",
    "UPDATE virtual_device_keys SET public_key_hex='changed'",
    'DELETE FROM virtual_device_keys',
])
def test_forbidden_mutation(protected,sql):
    with pytest.raises(IntegrityError, match='Protected evidence or binding'):
        with protected.begin() as c:c.execute(text(sql))


def test_only_allowed_lifecycle_updates(protected):
    with protected.begin() as c:
        c.execute(text("UPDATE virtual_signed_events SET observation_id='obs'"))
        c.execute(text("UPDATE forest_deployment_dossiers SET review_requested_at='time'"))
        c.execute(text('UPDATE virtual_device_keys SET active=true'))
        c.execute(text('UPDATE virtual_device_keys SET active=false'))
    for sql in ("UPDATE virtual_signed_events SET observation_id=NULL", "UPDATE virtual_signed_events SET observation_id='other'", "UPDATE forest_deployment_dossiers SET review_requested_at='later'", 'UPDATE forest_deployment_dossiers SET review_requested_at=NULL'):
        with pytest.raises(IntegrityError,match='Protected evidence or binding'):
            with protected.begin() as c:c.execute(text(sql))
    with protected.connect() as c:
        assert c.execute(text('SELECT observation_id FROM virtual_signed_events')).scalar_one()=='obs'
        assert c.execute(text('SELECT review_requested_at FROM forest_deployment_dossiers')).scalar_one()=='time'
        assert not c.execute(text('SELECT active FROM virtual_device_keys')).scalar_one()
