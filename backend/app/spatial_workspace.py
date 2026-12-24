"""Scoped synthetic local-grid visualization. No geographic coordinates or area claims."""
from fastapi import APIRouter, Depends, HTTPException, Path, Response
from sqlalchemy import text
from .auth import Principal, current_forest_principal
from .forest_rbac import role_permits
from .asu_sets import _SCOPE

from pydantic import BaseModel, ConfigDict
from typing import Literal
class SpatialBoundsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    xmin: int
    ymin: int
    xmax: int
    ymax: int


class SpatialPointResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    label: str
    x: int
    y: int


class SpatialWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unit_id: str
    grid: Literal["ARANYA-SYNTHETIC-LOCAL-GRID/1"]
    bounds: SpatialBoundsResponse
    items: list[SpatialPointResponse]
    has_more: bool
    simulated: Literal[True]
    geographic_location_verified: Literal[False]
    physical_activation_authorized: Literal[False]


_GRID = 'ARANYA-SYNTHETIC-LOCAL-GRID/1'
_UNIT = '''SELECT e.min_x AS xmin,e.min_y AS ymin,e.max_x AS xmax,e.max_y AS ymax FROM forest_synthetic_envelopes e
JOIN forest_spatial_grants p ON (p.organization_id,p.unit_id)=(e.organization_id,e.unit_id)
JOIN forest_context_grants g ON (g.organization_id,g.unit_id,g.user_id)=(p.organization_id,p.unit_id,p.user_id)
JOIN forest_units f ON (f.organization_id,f.id)=(e.organization_id,e.unit_id)
JOIN organizations o ON o.id=e.organization_id
JOIN users u ON u.id=p.user_id AND u.organization_id=e.organization_id
WHERE e.organization_id=:org AND e.unit_id=:unit AND p.user_id=:actor AND u.role=:role
AND e.active=true AND p.active=true AND g.active=true AND f.active=true AND u.active=true AND o.org_type='FOREST_DEPARTMENT' '''


def valid_bounds(b):
    return all(type(b[k]) is int for k in ('xmin','ymin','xmax','ymax')) and 0<=b['xmin']<b['xmax']<=1000000 and 0<=b['ymin']<b['ymax']<=1000000


def contains(b,point):
    return all(type(point[k]) is int for k in ('x','y')) and b['xmin']<=point['x']<=b['xmax'] and b['ymin']<=point['y']<=b['ymax']


def make_spatial_router(engine, *, simulation: bool):
    router=APIRouter(prefix='/api/v1/forest/units/{unit_id}/spatial-workspace',tags=['synthetic-spatial'])

    @router.get('', response_model=SpatialWorkspaceResponse)
    def listing(response: Response, unit_id: str=Path(min_length=1,max_length=40), principal: Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation or not role_permits(principal.role,'spatial:read'):
            raise HTTPException(403,'Synthetic spatial access not permitted')
        p=dict(org=principal.organization_id,unit=unit_id,actor=principal.user_id,role=principal.role.value)
        with engine.begin() as c:
            if c.dialect.name=='sqlite':
                c.exec_driver_sql('BEGIN'); lock=''
            elif c.dialect.name=='postgresql':
                lock=' FOR SHARE'
            else: raise HTTPException(503,'Unsupported database')
            b=c.execute(text(_UNIT+(lock+' OF e,p,g,f,o,u' if lock else '')),p).mappings().one_or_none()
            if b is None: raise HTTPException(404,'Spatial context not found')
            if not valid_bounds(b): raise HTTPException(409,'Spatial envelope integrity failure')
            scope=_SCOPE.replace('WHERE s.organization_id','JOIN forest_synthetic_set_points z ON (z.organization_id,z.unit_id,z.set_id)=(s.organization_id,s.unit_id,s.id)\nWHERE s.organization_id',1)
            rows=c.execute(text('SELECT s.id,s.label,z.x,z.y '+scope+' AND z.active=true ORDER BY s.id LIMIT 101'+(lock+' OF s,p,g,f,o,u,z' if lock else '')),p).mappings().all()
            if any(not contains(b,r) for r in rows): raise HTTPException(409,'Set position outside synthetic envelope')
            if lock:
                # Native PostGIS is required for the PostgreSQL path; no silent fallback.
                if not c.execute(text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname='postgis')")).scalar_one():
                    raise HTTPException(503,'PostGIS unavailable')
                for row in rows:
                    ok=c.execute(text('SELECT ST_Covers(ST_MakeEnvelope(:xmin,:ymin,:xmax,:ymax,0),ST_SetSRID(ST_MakePoint(:x,:y),0))'),{**b,**row}).scalar_one()
                    if not ok: raise HTTPException(409,'Spatial containment failure')
        return {'unit_id':unit_id,'grid':_GRID,'bounds':dict(b),'items':[dict(r) for r in rows[:100]],'has_more':len(rows)>100,
                'simulated':True,'geographic_location_verified':False,'physical_activation_authorized':False}
    return router
