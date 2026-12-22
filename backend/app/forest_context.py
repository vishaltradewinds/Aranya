"""Read-only departmental context with explicit, current database authority."""
from pydantic import BaseModel, ConfigDict
from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy import text
from .auth import Principal, allowed, current_forest_principal

_CONTEXT = text("""
SELECT f.id, f.name, f.kind
FROM forest_units AS f
JOIN organizations AS o ON o.id = f.organization_id
JOIN forest_context_grants AS g
  ON g.organization_id = f.organization_id AND g.unit_id = f.id
JOIN users AS u ON u.id = g.user_id AND u.organization_id = f.organization_id
WHERE f.organization_id = :org AND f.id = :unit AND u.id = :user
  AND u.role = :role AND o.org_type = 'FOREST_DEPARTMENT'
  AND f.active = true AND g.active = true AND u.active = true
""")


class ForestContextResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    kind: str


def read_context(connection, principal: Principal, unit_id: str):
    if not allowed(principal, "forest:context:read"):
        return None
    row = connection.execute(_CONTEXT, {
        "org": principal.organization_id,
        "unit": unit_id,
        "user": principal.user_id,
        "role": principal.role.value,
    }).mappings().one_or_none()
    return dict(row) if row is not None else None


def make_forest_router(engine):
    router = APIRouter(prefix="/api/v1/forest", tags=["forest-context"])

    @router.get("/units/{unit_id}/context", response_model=ForestContextResponse)
    def get_context(unit_id: str = Path(min_length=1, max_length=40),
                    principal: Principal = Depends(current_forest_principal)):
        with engine.connect() as connection:
            result = read_context(connection, principal, unit_id)
        if result is None:
            raise HTTPException(404, "Forest context not found")
        return result

    return router
