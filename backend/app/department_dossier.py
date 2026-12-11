"""Actor-bound dossier qualification using existing restricted transaction routers.

Synthetic only. This is an injectable ASGI factory for disposable acceptance,
not a production credential provisioner or a network-facing deployment entry.
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy import text
from .auth import Principal, Role, current_forest_principal
from .schema_readiness import check_runtime_role
from .forest_context import make_forest_router
from .deployment_dossier import make_dossier_router
from .dossier_review import make_dossier_review_router
from .site_design_api import make_site_design_router

BASE='/api/v1/forest/units/{unit_id}'
COMMON={(BASE+'/context','GET')}
FIELD_ROUTES=COMMON | {
    (BASE+'/dossiers','GET'),(BASE+'/dossiers','POST'),
    (BASE+'/dossiers/{dossier_id}/engineering-export','GET'),
    (BASE+'/dossiers/{dossier_id}/request-review','POST'),
    (BASE+'/site-design','POST'),
    (BASE+'/site-design/preparedness','POST'),
    (BASE+'/site-design/ecology','POST'),
}
REVIEW_ROUTES=COMMON | {
    (BASE+'/dossier-review','GET'),
    (BASE+'/dossier-review/{dossier_id}/engineering-export','GET'),
    (BASE+'/dossier-review/{dossier_id}','POST'),
}


def make_department_dossier_app(engine, *, actor: Principal, login: str, simulation):
    if (simulation is not True or engine.dialect.name!='postgresql'
            or actor.role not in (Role.FOREST_FIELD,Role.FOREST_SUPERVISOR)
            or not login or engine.url.username!=login):
        raise RuntimeError('Invalid departmental dossier qualification profile')
    field=actor.role==Role.FOREST_FIELD
    expected=FIELD_ROUTES if field else REVIEW_ROUTES

    @asynccontextmanager
    async def lifespan(_app):
        with engine.connect() as c:
            check_runtime_role(c)
            if tuple(c.execute(text('SELECT session_user,current_user')).one())!=(login,login):
                raise RuntimeError('Departmental execution login mismatch')
            rows=c.execute(text('SELECT id,organization_id,role FROM public.users WHERE active=true')).all()
            if [tuple(r) for r in rows]!=[(actor.user_id,actor.organization_id,actor.role.value)]:
                raise RuntimeError('Departmental actor binding not established')
        yield

    app=FastAPI(title='ARANYA actor-bound dossier qualification',lifespan=lifespan,
                docs_url=None,redoc_url=None,openapi_url=None)

    def bound_principal(principal: Principal=Depends(current_forest_principal)):
        # Compare the trusted server configuration to authenticated claims.
        # Existing SQL authorization still rechecks grants for every action.
        if (principal.user_id,principal.organization_id,principal.role)!=(
                actor.user_id,actor.organization_id,actor.role):
            raise HTTPException(404,'Departmental execution context not found')
        return principal

    routers=[make_forest_router(engine)]
    if field:
        routers.extend((make_dossier_router(engine,simulation=True),
                        make_site_design_router(engine,simulation=True)))
    else:
        routers.append(make_dossier_review_router(engine,simulation=True))
    declared=[]
    for router in routers:
        for route in router.routes:
            if not hasattr(route,'path') or not hasattr(route,'methods'):
                raise RuntimeError('Unexpected nested departmental router')
            declared.extend((route.path,method) for method in route.methods)
    if len(declared)!=len(expected) or set(declared)!=expected:
        raise RuntimeError('Unexpected departmental write routes')
    for router in routers:
        # App-level route dependency is additive. Original route auth and
        # database authorization remain intact, including current grant locks.
        app.include_router(router,dependencies=[Depends(bound_principal)])
    actual={(path,method.upper()) for path,operations in app.openapi()['paths'].items()
            for method in operations}
    if actual!=expected:
        raise RuntimeError('Unexpected assembled departmental write routes')
    return app
