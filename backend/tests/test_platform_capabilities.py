from types import SimpleNamespace

from fastapi import APIRouter, FastAPI

from app.platform_capabilities import capability_document


def _runtime():
    return SimpleNamespace(
        environment="test",
        application_domain="combined_lab",
        simulation=True,
        managed=False,
        forest_enabled=True,
        economy_enabled=True,
    )


def test_capability_discovery_resolves_included_forest_router():
    app = FastAPI()
    router = APIRouter(prefix="/api/v1/forest")

    @router.get("/units/{unit_id}/context")
    def read_context(unit_id: str):
        return {"id": unit_id, "name": "Synthetic beat", "kind": "BEAT"}

    app.include_router(router)

    result = capability_document(app, _runtime())

    assert result["features"]["forest_context"]["available"] is True
    assert result["features"]["forest_context"]["mode"] == "simulation"


def test_capability_discovery_fails_closed_when_forest_route_is_absent():
    app = FastAPI()

    result = capability_document(app, _runtime())

    assert result["features"]["forest_context"]["available"] is False
    assert result["features"]["forest_context"]["mode"] == "unavailable"
