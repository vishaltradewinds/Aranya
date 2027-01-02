"""Read-only synthetic set inventory. No device provisioning or activation."""
from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from .auth import Principal, current_forest_principal
from .forest_rbac import role_permits

class ASUSetItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    label: str


class ASUSetListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[ASUSetItemResponse]
    has_more: bool
    simulated: bool
    physical_activation_authorized: bool


_SCOPE = '''FROM forest_asu_sets s
JOIN forest_asu_set_grants p ON p.organization_id=s.organization_id AND p.unit_id=s.unit_id AND p.set_id=s.id
JOIN forest_context_grants g ON g.organization_id=p.organization_id AND g.unit_id=p.unit_id AND g.user_id=p.user_id
JOIN forest_units f ON f.organization_id=s.organization_id AND f.id=s.unit_id
JOIN organizations o ON o.id=s.organization_id
JOIN users u ON u.id=p.user_id AND u.organization_id=s.organization_id
WHERE s.organization_id=:org AND s.unit_id=:unit AND p.user_id=:actor
AND u.role=:role AND o.org_type='FOREST_DEPARTMENT'
AND s.active=true AND p.active=true AND g.active=true AND f.active=true AND u.active=true'''


def make_asu_sets_router(engine, *, simulation: bool):
    router = APIRouter(prefix='/api/v1/forest/units/{unit_id}/asu-sets', tags=['virtual-asu-sets'])

    @router.get('',response_model=ASUSetListResponse)
    def listing(unit_id: str = Path(min_length=1, max_length=40),
                principal: Principal = Depends(current_forest_principal)):
        if not simulation or not role_permits(principal.role, 'telemetry:submit'):
            raise HTTPException(403, 'Synthetic set inventory not permitted')
        params = dict(org=principal.organization_id, unit=unit_id,
                      actor=principal.user_id, role=principal.role.value)
        with engine.connect() as c:
            if c.dialect.name not in {'sqlite','postgresql'}:
                raise HTTPException(503, 'Unsupported database')
            rows = c.execute(text('SELECT s.id,s.label '+_SCOPE+' ORDER BY s.id LIMIT 101'),params).mappings().all()
        return {'items':[dict(row) for row in rows[:100]], 'has_more':len(rows)>100,
                'simulated':True, 'physical_activation_authorized':False}
    return router
