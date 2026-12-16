"""Read-only native PostGIS and route-boundary smoke; requires migrated disposable lab DB."""
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.auth import Principal, Role, issue_token
from app.db import engine
from app.spatial_workspace import make_spatial_router
from app.spatial_assessment import make_spatial_assessment_router


def main():
    if engine.dialect.name != "postgresql":
        raise SystemExit("spatial PostGIS probe requires PostgreSQL")
    with engine.connect() as c:
        extension = c.execute(text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname='postgis')")).scalar_one()
        assert extension, "PostGIS extension is not installed"
        envelope = "ST_MakeEnvelope(0,0,100,100,0)"
        cases = [(0,0,True),(50,50,True),(100,100,True),(-1,50,False),(101,50,False)]
        for x,y,expected in cases:
            actual = c.execute(text(f"SELECT ST_Covers({envelope},ST_SetSRID(ST_MakePoint(:x,:y),0))"),{"x":x,"y":y}).scalar_one()
            assert actual is expected, (x,y,actual,expected)
        srid = c.execute(text(f"SELECT ST_SRID({envelope})")).scalar_one()
        assert srid == 0, srid

    app = FastAPI()
    app.include_router(make_spatial_router(engine, simulation=True))
    app.include_router(make_spatial_assessment_router(engine, simulation=True))
    principal = Principal("spatial-probe-actor", "spatial-probe-org", Role.FOREST_SUPERVISOR)
    headers = {"Authorization": "Bearer " + issue_token(principal)}
    with TestClient(app) as client:
        workspace = "/api/v1/forest/units/__spatial_probe_missing__/spatial-workspace"
        assessment = "/api/v1/forest/units/__spatial_probe_missing__/asu-sets/__missing__/spatial-assessment?run=probe"
        assert client.get(workspace).status_code == 401
        assert client.get(assessment).status_code == 401
        assert client.get(workspace, headers=headers).status_code == 404
        assert client.get(assessment, headers=headers).status_code == 404
    print("Native PostGIS spatial geometry and API auth/scope smoke: 9/9 passed")


if __name__ == "__main__":
    main()
