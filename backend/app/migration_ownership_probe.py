"""Disposable PostgreSQL 16 migration ownership proof, not production provisioning."""
from pathlib import Path
from secrets import token_hex
import json

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from .db_security_probe import identity, require, scalar, expect_sqlstate
from .schema_readiness import check_runtime_role, check_database, expected_heads

DATABASE = 'aranya_ownership_fixture'
OWNER = 'aranya_fixture_schema_owner'
MIGRATOR = 'aranya_fixture_migrator'
RUNTIME = 'aranya_fixture_runtime'
ROLES = (OWNER, MIGRATOR, RUNTIME)
ORG = 'synthetic-migration-history'


def run(lab):
    with lab.connect() as c:
        identity(c)
        require(scalar(c,'SELECT count(*) FROM pg_database WHERE datname=:name',{'name':DATABASE})==0,'Ownership database exists')
        for role in ROLES:
            require(scalar(c,'SELECT count(*) FROM pg_roles WHERE rolname=:name',{'name':role})==0,'Ownership role exists')
        # Capture the application relation names, excluding PostGIS extension objects.
        expected = set(c.execute(text("""SELECT c.relname FROM pg_class c
            JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND c.relkind IN ('r','p')
              AND NOT EXISTS (SELECT 1 FROM pg_depend d
                WHERE d.classid='pg_class'::regclass AND d.objid=c.oid AND d.deptype='e')""")).scalars())
    require('alembic_version' in expected and 'organizations' in expected,'Unexpected source catalog')
    passwords={role:token_hex(24) for role in (MIGRATOR,RUNTIME)}
    roles_created=False
    db_created=False
    engines=[]
    checks=0
    try:
        with lab.begin() as c:
            identity(c)
            c.exec_driver_sql(f'CREATE ROLE {OWNER} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS')
            for role,password in passwords.items():
                c.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
            c.exec_driver_sql(f'GRANT {OWNER} TO {MIGRATOR} WITH INHERIT FALSE, SET TRUE')
        roles_created=True
        with lab.connect().execution_options(isolation_level='AUTOCOMMIT') as c:
            identity(c)
            c.exec_driver_sql(f'CREATE DATABASE {DATABASE} TEMPLATE template0')
        db_created=True
        def connect(role=None):
            url=lab.url.set(database=DATABASE)
            if role is not None:
                url=url.set(username=role,password=passwords[role])
            engine=create_engine(url,poolclass=NullPool,hide_parameters=True)
            engines.append(engine)
            return engine
        admin=connect()
        with admin.begin() as c:
            require(tuple(c.execute(text('SELECT current_database(),current_user')).one())==(DATABASE,'aranya_lab'),'Wrong ownership database')
            c.exec_driver_sql(f'REVOKE ALL ON DATABASE {DATABASE} FROM PUBLIC')
            c.exec_driver_sql(f'GRANT CONNECT ON DATABASE {DATABASE} TO {MIGRATOR},{RUNTIME}')
            c.exec_driver_sql('REVOKE ALL ON SCHEMA public FROM PUBLIC')
            c.exec_driver_sql(f'ALTER SCHEMA public OWNER TO {OWNER}')
            c.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {RUNTIME}')
        migrator=connect(MIGRATOR)
        with migrator.begin() as c:
            require(tuple(c.execute(text('SELECT current_database(),session_user,current_user')).one())==(DATABASE,MIGRATOR,MIGRATOR),'Wrong migration login')
            require(scalar(c,f"SELECT pg_has_role(current_user,'{OWNER}','SET') AND NOT pg_has_role(current_user,'{OWNER}','USAGE')"),'Owner privilege not explicitly gated')
            expect_sqlstate(c,'CREATE TABLE public.forbidden_before_role(id integer)','42501')
            expect_sqlstate(c,f'SET ROLE {RUNTIME}','42501')
            checks+=4
            c.exec_driver_sql(f'SET LOCAL ROLE {OWNER}')
            require(scalar(c,'SELECT current_user')==OWNER,'Schema owner role not assumed')
            config=Config()
            config.set_main_option('script_location',str(Path(__file__).resolve().parents[1]/'alembic'))
            config.attributes['connection']=c
            command.upgrade(config,'0001_aranya_initial')
            c.execute(text("INSERT INTO public.organizations(id,name,org_type,created_at) VALUES (:org,'Historical synthetic fixture','FOREST_DEPARTMENT',now())"),{'org':ORG})
            command.upgrade(config,'head')
            command.upgrade(config,'head')
            require(scalar(c,'SELECT name FROM public.organizations WHERE id=:org',{'org':ORG})=='Historical synthetic fixture','Historical row lost')
            rows=c.execute(text("""SELECT c.relname,pg_get_userbyid(c.relowner) AS owner
                FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname='public' AND c.relkind IN ('r','p')""")).all()
            require({row[0] for row in rows}==expected,'Migration table inventory differs')
            require(all(row[1]==OWNER for row in rows),'Unexpected application table owner')
            require(set(c.execute(text('SELECT version_num FROM public.alembic_version')).scalars())==set(expected_heads()),'Migration revision mismatch')
            require(scalar(c,"SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.proname LIKE 'aranya_guard_%' AND pg_get_userbyid(p.proowner)<>:owner",{'owner':OWNER})==0,'Guard routine owner mismatch')
            checks+=6
            c.exec_driver_sql(f'GRANT SELECT ON public.alembic_version, public.organizations TO {RUNTIME}')
            c.exec_driver_sql('ALTER TABLE public.organizations ENABLE ROW LEVEL SECURITY')
            c.exec_driver_sql(f"CREATE POLICY fixture_runtime_read ON public.organizations FOR SELECT TO {RUNTIME} USING (id='{ORG}')")
        runtime=connect(RUNTIME)
        check_database(runtime,managed=True,require_restricted_role=True)
        with runtime.begin() as c:
            check_runtime_role(c)
            require(scalar(c,'SELECT id FROM public.organizations')==ORG,'Runtime fixture unavailable')
            checks+=2
            for sql in (f'SET ROLE {OWNER}',f'SET ROLE {MIGRATOR}',
                'CREATE TABLE public.forbidden_runtime(id integer)',
                'ALTER TABLE public.organizations DISABLE ROW LEVEL SECURITY',
                'UPDATE public.organizations SET name=name WHERE false',
                'UPDATE public.alembic_version SET version_num=version_num WHERE false',
                'SELECT * FROM public.users'):
                expect_sqlstate(c,sql,'42501')
                checks+=1
        return {'ownership_checks':checks,'tables_reconciled':len(expected),'synthetic':True,'production_roles_changed':False}
    finally:
        for engine in engines: engine.dispose()
        if db_created:
            with lab.connect().execution_options(isolation_level='AUTOCOMMIT') as c:
                identity(c)
                c.exec_driver_sql(f'DROP DATABASE {DATABASE}')
        if roles_created:
            with lab.begin() as c:
                identity(c)
                for role in (RUNTIME,MIGRATOR,OWNER):
                    c.exec_driver_sql(f'DROP ROLE {role}')


def main():
    from .db import engine,RUNTIME as config
    require(config.integrated_lab and config.simulation and config.environment=='test' and engine.dialect.name=='postgresql','Disposable native lab required')
    check_database(engine,managed=True)
    try:
        result=run(engine)
    except Exception:
        raise RuntimeError('Disposable migration ownership acceptance failed') from None
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__': main()
