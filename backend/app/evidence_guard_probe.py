"""Disposable native acceptance for migration 0013; all probe writes roll back."""
import json
from sqlalchemy import text
from .db_security_probe import identity, scalar, require, expect_sqlstate


DENIED = (
    "UPDATE wildfire_observations SET note='altered'",
    'DELETE FROM wildfire_observations',
    "UPDATE wildfire_review_decisions SET reason='altered'",
    'DELETE FROM wildfire_review_decisions',
    "UPDATE forest_dossier_reviews SET reason='altered'",
    'DELETE FROM forest_dossier_reviews',
    "UPDATE virtual_signed_events SET payload_hex='00'",
    "UPDATE virtual_signed_events SET received_at='altered'",
    'UPDATE virtual_signed_events SET observation_id=NULL WHERE observation_id IS NOT NULL',
    'DELETE FROM virtual_signed_events',
    'TRUNCATE virtual_signed_events',
    "UPDATE forest_deployment_dossiers SET payload='altered'",
    "UPDATE forest_deployment_dossiers SET review_requested_at='later'",
    'DELETE FROM forest_deployment_dossiers',
    "UPDATE virtual_device_keys SET public_key_hex='altered'",
    'DELETE FROM virtual_device_keys',
)


def probe(engine):
    with engine.connect() as c:
        tx=c.begin()
        try:
            identity(c)
            require(scalar(c,'SELECT count(*) FROM virtual_signed_events')==6,'Expected seeded evidence')
            require(scalar(c,'SELECT count(*) FROM forest_deployment_dossiers')==0,'Expected empty dossier fixture')
            p={'digest':'a'*64}
            c.execute(text("INSERT INTO forest_deployment_dossiers VALUES ('synthetic-lab','synthetic-beat','guard-probe','field','guard-probe','{}',:digest,'time',NULL)"),p)
            require(c.execute(text("UPDATE forest_deployment_dossiers SET review_requested_at='time' WHERE id='guard-probe'")).rowcount==1,'Dossier request failed')
            c.execute(text("INSERT INTO forest_dossier_reviews VALUES ('synthetic-lab','synthetic-beat','guard-probe','reviewer',:digest,'RETURN_FOR_CORRECTION','synthetic','time')"),p)
            require(c.execute(text("UPDATE virtual_device_keys SET active=false WHERE id='lab-weather-01'")).rowcount==1,'Key deactivation failed')
            require(scalar(c,"SELECT active FROM virtual_device_keys WHERE id='lab-weather-01'") is False,'Key remains active')
            for sql in DENIED:
                expect_sqlstate(c,sql,'23514')
        finally:
            tx.rollback()
    with engine.connect() as c:
        require(scalar(c,'SELECT count(*) FROM virtual_signed_events')==6,'Evidence changed')
        require(scalar(c,'SELECT count(*) FROM forest_deployment_dossiers')==0,'Probe dossier persists')
        require(scalar(c,"SELECT active FROM virtual_device_keys WHERE id='lab-weather-01'") is True,'Key state changed')
    return {'denied_mutations':len(DENIED),'allowed_updates':2,'rollback_checks':3,'synthetic':True}


def main():
    from .db import engine, RUNTIME
    from .schema_readiness import check_database
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=='test' and engine.dialect.name=='postgresql','Disposable lab required')
    check_database(engine,managed=True)
    print(json.dumps(probe(engine),sort_keys=True))


if __name__=='__main__':main()
