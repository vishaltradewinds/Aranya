"""Department-only read qualification application. No production entry point.

Uses the existing router factories, not a second data model. Only the four
synthetic read surfaces are admitted. The supplied engine must authenticate
as a non-owner scoped login; an owner lab connection is never accepted.
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from .schema_readiness import check_database
from .forest_context import make_forest_router
from .asu_sets import make_asu_sets_router
from .equipment_workspace import make_equipment_workspace_router
from .device_health import make_device_health_router

READ_TABLES = frozenset({
    'alembic_version','organizations','users','forest_units',
    'forest_context_grants','forest_asu_sets','forest_asu_set_grants',
    'forest_device_admin_grants','virtual_device_keys',
    'virtual_device_provision_records','virtual_signed_events',
})
READ_ROUTES = frozenset({
    '/api/v1/forest/units/{unit_id}/context',
    '/api/v1/forest/units/{unit_id}/asu-sets',
    '/api/v1/forest/units/{unit_id}/equipment-workspace',
    '/api/v1/forest/units/{unit_id}/device-health',
})
# Extension-owned objects are excluded from the application-table inventory;
# extension privileges and routine execution need separate qualification.
CATALOG = text("""
SELECT c.relname, c.relrowsecurity,
       pg_catalog.has_table_privilege(c.oid,'SELECT') AS readable,
       pg_catalog.has_any_column_privilege(c.oid,'SELECT') AS column_readable,
       pg_catalog.has_table_privilege(c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
         OR pg_catalog.has_any_column_privilege(c.oid,'INSERT,UPDATE,REFERENCES') AS writable
FROM pg_catalog.pg_class c
JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')
AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_depend d
  WHERE d.classid='pg_catalog.pg_class'::regclass AND d.objid=c.oid
    AND d.refclassid='pg_catalog.pg_extension'::regclass AND d.deptype='e')
""")


def check_read_profile(engine):
    check_database(engine,managed=True,require_restricted_role=True)
    with engine.connect() as c:
        if c.execute(text("SHOW transaction_read_only")).scalar_one()!='on':
            raise RuntimeError('Department qualification requires read-only transactions')
        rows=c.execute(CATALOG).mappings().all()
        found=set()
        for row in rows:
            name=row['relname']
            if row['writable'] is not False:
                raise RuntimeError('Department read profile has write privileges')
            if name in READ_TABLES:
                if row['readable'] is not True or (name!='alembic_version' and row['relrowsecurity'] is not True):
                    raise RuntimeError('Department read profile missing scoped table access')
                found.add(name)
            elif row['readable'] is not False or row['column_readable'] is not False:
                raise RuntimeError('Department read profile has unexpected table access')
        if found!=READ_TABLES:
            raise RuntimeError('Department read profile incomplete')


def make_department_read_app(engine, *, simulation):
    if simulation is not True or engine.dialect.name!='postgresql':
        raise RuntimeError('Department read qualification requires synthetic PostgreSQL')
    read_engine=engine.execution_options(postgresql_readonly=True)

    @asynccontextmanager
    async def lifespan(_app):
        check_read_profile(read_engine)
        yield

    app=FastAPI(title='ARANYA departmental read qualification',lifespan=lifespan,
                docs_url=None,redoc_url=None,openapi_url=None)
    routers=[make_forest_router(read_engine)]
    routers.extend(factory(read_engine,simulation=True) for factory in
                   (make_asu_sets_router,make_equipment_workspace_router,make_device_health_router))
    declared=[]
    for router in routers:
        for route in router.routes:
            if not hasattr(route,'path') or not hasattr(route,'methods'):
                raise RuntimeError('Unexpected nested departmental router')
            declared.append((route.path,tuple(sorted(route.methods or ()))))
    if len(declared)!=len(READ_ROUTES) or set(declared)!={(path,('GET',)) for path in READ_ROUTES}:
        raise RuntimeError('Unexpected department route inventory')
    for router in routers:
        app.include_router(router)

    @app.get('/health/ready')
    def ready():
        try:
            check_read_profile(read_engine)
        except Exception:
            return JSONResponse(status_code=503,content={'status':'not_ready'})
        return {'status':'ready'}

    # Validate the fully assembled public contract without depending on FastAPI's
    # internal included-router representation. The schema is never served.
    routes={(path,method.upper()) for path,operations in app.openapi()['paths'].items()
            for method in operations}
    if routes!={(path,'GET') for path in READ_ROUTES|{'/health/ready'}}:
        raise RuntimeError('Unexpected department route inventory')
    return app
