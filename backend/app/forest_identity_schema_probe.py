"""Rollback-only PostgreSQL 16 forest identity migration acceptance."""
import json
from sqlalchemy import text
from .db_security_probe import require,identity,scalar,expect_sqlstate

TABLES=["forest_identity_authorities","forest_identity_requests","forest_identity_approvals","forest_identity_receipts","forest_identity_bindings","forest_identity_proofs","forest_identity_epochs","forest_identity_consents"]
IMMUTABLE=("requests","approvals","receipts","bindings","consents")
ROLE="aranya_forest_identity_unprivileged_probe"


def run(engine):
    with engine.connect() as c:
        tx=c.begin()
        try:
            identity(c)
            require(scalar(c,"SELECT version_num FROM public.alembic_version")=="0033_forest_identity_consent","Wrong schema")
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:role",{"role":ROLE})==0,"Existing role")
            for table in TABLES:
                require(scalar(c,f"SELECT count(*) FROM public.{table}")==0,"Unexpected identity rows")
            require(scalar(c,"""SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgenabled='O'
                AND tgname IN ('aranya_protect_row','aranya_protect_truncate') AND tgrelid IN
                ('public.forest_identity_requests'::regclass,'public.forest_identity_approvals'::regclass,
                'public.forest_identity_receipts'::regclass,'public.forest_identity_bindings'::regclass,'public.forest_identity_consents'::regclass)""")==10,"Missing protection")
            c.exec_driver_sql(f"CREATE ROLE {ROLE} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {ROLE}")
            c.exec_driver_sql(f"SET LOCAL ROLE {ROLE}")
            for table in TABLES:
                expect_sqlstate(c,f"SELECT * FROM public.{table}","42501")
                expect_sqlstate(c,f"DELETE FROM public.{table} WHERE false","42501")
            c.exec_driver_sql("RESET ROLE")
            # TRUNCATE all FK-related tables together; guards must deny even empty tables.
            expect_sqlstate(c,"TRUNCATE "+",".join("public."+t for t in TABLES),"23514")
            return dict(empty_tables=len(TABLES),immutable_triggers=10,unprivileged_denials=16,
                        truncate_denied=True,synthetic=True,production_authorized=False)
        finally:
            tx.rollback()


def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and engine.dialect.name=="postgresql","Disposable native lab required")
    print(json.dumps(run(engine),sort_keys=True))


if __name__=="__main__":main()
