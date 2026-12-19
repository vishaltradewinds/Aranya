"""Native PostgreSQL/PostGIS route acceptance on disposable migrated lab DB only."""
from datetime import datetime, timezone
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from sqlalchemy import text
from app.auth import Principal, Role, issue_token
from app.db import engine

ORG = "__aranya_spatial_probe_org__"
RESERVE = "__aranya_spatial_probe_reserve__"
DIVISION = "__aranya_spatial_probe_division__"
RANGE = "__aranya_spatial_probe_range__"
UNIT = "__aranya_spatial_probe_unit__"
SIBLING = "__aranya_spatial_probe_sibling__"
FIELD = "__aranya_spatial_probe_field__"
REVIEWER = "__aranya_spatial_probe_reviewer__"
SET = "__aranya_spatial_probe_set__"


def seed():
    now = datetime.now(timezone.utc)
    with engine.begin() as c:
        c.execute(text("INSERT INTO organizations(id,name,org_type,created_at) VALUES (:org,'Disposable spatial qualification','FOREST_DEPARTMENT',:now)"), {"org":ORG,"now":now})
        c.execute(text("INSERT INTO users(id,organization_id,name,role,active,created_at) VALUES (:field,:org,'Synthetic field actor','FOREST_FIELD',true,:now),(:reviewer,:org,'Synthetic independent reviewer','FOREST_SUPERVISOR',true,:now)"), {"field":FIELD,"reviewer":REVIEWER,"org":ORG,"now":now})
        c.execute(text("INSERT INTO forest_units(organization_id,id,parent_id,name,kind,active) VALUES (:org,:id,NULL,'Disposable synthetic reserve','RESERVE',true)"), {"org":ORG,"id":RESERVE})
        c.execute(text("INSERT INTO forest_units(organization_id,id,parent_id,name,kind,active) VALUES (:org,:id,:parent,'Disposable synthetic division','DIVISION',true)"), {"org":ORG,"id":DIVISION,"parent":RESERVE})
        c.execute(text("INSERT INTO forest_units(organization_id,id,parent_id,name,kind,active) VALUES (:org,:id,:parent,'Disposable synthetic range','RANGE',true)"), {"org":ORG,"id":RANGE,"parent":DIVISION})
        c.execute(text("INSERT INTO forest_units(organization_id,id,parent_id,name,kind,active) VALUES (:org,:unit,:parent,'Disposable synthetic beat','BEAT',true),(:org,:sibling,:parent,'Unassigned synthetic sibling beat','BEAT',true)"), {"org":ORG,"unit":UNIT,"sibling":SIBLING,"parent":RANGE})
        for actor in (FIELD, REVIEWER):
            c.execute(text("INSERT INTO forest_context_grants(organization_id,unit_id,user_id,active) VALUES (:org,:unit,:actor,true)"), {"org":ORG,"unit":UNIT,"actor":actor})
        c.execute(text("INSERT INTO forest_review_grants(organization_id,unit_id,user_id,active) VALUES (:org,:unit,:actor,true)"), {"org":ORG,"unit":UNIT,"actor":REVIEWER})
        c.execute(text("INSERT INTO forest_asu_sets(organization_id,unit_id,id,label,active) VALUES (:org,:unit,:set,'Synthetic PostGIS test set',true)"), {"org":ORG,"unit":UNIT,"set":SET})
        for actor in (FIELD, REVIEWER):
            c.execute(text("INSERT INTO forest_asu_set_grants(organization_id,unit_id,set_id,user_id,active) VALUES (:org,:unit,:set,:actor,true)"), {"org":ORG,"unit":UNIT,"set":SET,"actor":actor})
        for actor in (FIELD, REVIEWER):
            c.execute(text("INSERT INTO forest_spatial_grants(organization_id,unit_id,user_id,active) VALUES (:org,:unit,:actor,true)"), {"org":ORG,"unit":UNIT,"actor":actor})
        c.execute(text("INSERT INTO forest_synthetic_envelopes(organization_id,unit_id,min_x,min_y,max_x,max_y,active) VALUES (:org,:unit,0,0,100,100,true)"), {"org":ORG,"unit":UNIT})
        c.execute(text("INSERT INTO forest_synthetic_set_points(organization_id,unit_id,set_id,x,y,active) VALUES (:org,:unit,:set,0,100,true)"), {"org":ORG,"unit":UNIT,"set":SET})


def cleanup():
    with engine.begin() as c:
        c.execute(text("DELETE FROM forest_synthetic_set_points WHERE organization_id=:org"), {"org":ORG})
        c.execute(text("DELETE FROM forest_synthetic_envelopes WHERE organization_id=:org"), {"org":ORG})
        c.execute(text("DELETE FROM forest_spatial_grants WHERE organization_id=:org"), {"org":ORG})
        c.execute(text("DELETE FROM forest_asu_set_grants WHERE organization_id=:org"), {"org":ORG})
        c.execute(text("DELETE FROM forest_asu_sets WHERE organization_id=:org"), {"org":ORG})
        c.execute(text("DELETE FROM forest_review_grants WHERE organization_id=:org"), {"org":ORG})
        c.execute(text("DELETE FROM forest_context_grants WHERE organization_id=:org"), {"org":ORG})
        c.execute(text("DELETE FROM forest_units WHERE organization_id=:org AND parent_id IS NOT NULL"), {"org":ORG})
        c.execute(text("DELETE FROM forest_units WHERE organization_id=:org AND parent_id IS NULL"), {"org":ORG})
        c.execute(text("DELETE FROM users WHERE organization_id=:org"), {"org":ORG})
        c.execute(text("DELETE FROM organizations WHERE id=:org"), {"org":ORG})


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
        assert c.execute(text(f"SELECT ST_SRID({envelope})")).scalar_one() == 0

    field_token = issue_token(Principal(FIELD, ORG, Role.FOREST_FIELD))
    reviewer_token = issue_token(Principal(REVIEWER, ORG, Role.FOREST_SUPERVISOR))
    workspace = f"http://127.0.0.1:8000/api/v1/forest/units/{UNIT}/spatial-workspace"
    assessment = f"http://127.0.0.1:8000/api/v1/forest/units/{UNIT}/asu-sets/{SET}/spatial-assessment?run=probe"

    def get(url, token=None):
        headers = {"Authorization": "Bearer " + token} if token else {}
        try:
            with urlopen(Request(url, headers=headers), timeout=10) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, json.loads(error.read())

    try:
        seed()
        status, _ = get(workspace)
        assert status == 401, status
        status, _ = get(assessment)
        assert status == 401, status
        status, data = get(workspace, field_token)
        assert status == 200, data
        assert data["items"] == [{"id":SET,"label":"Synthetic PostGIS test set","x":0,"y":100}]
        assert data["simulated"] is True and data["geographic_location_verified"] is False
        status, result = get(assessment, reviewer_token)
        assert status == 200, result
        assert result["assessment_state"] == "NO_CANDIDATE_EVIDENCE"
        assert result["current_set_position"] == {"x":0,"y":100}
        assert result["simulated"] is True and result["operational_incident"] is False
        assert get(f"http://127.0.0.1:8000/api/v1/forest/units/{UNIT}/spatial-workspace", field_token)[0] == 200
        assert get(f"http://127.0.0.1:8000/api/v1/forest/units/__unknown_spatial_unit__/spatial-workspace", field_token)[0] == 404
        for ancestor in (RESERVE, DIVISION, RANGE):
            assert get(f"http://127.0.0.1:8000/api/v1/forest/units/{ancestor}/spatial-workspace", field_token)[0] == 404
        assert get(f"http://127.0.0.1:8000/api/v1/forest/units/{SIBLING}/spatial-workspace", field_token)[0] == 404
        assert get(workspace, issue_token(Principal(FIELD, ORG, Role.ADMIN)))[0] == 403
        with engine.begin() as c:
            c.execute(text("UPDATE forest_synthetic_set_points SET x=101 WHERE organization_id=:org AND unit_id=:unit AND set_id=:set"), {"org":ORG,"unit":UNIT,"set":SET})
        assert get(workspace, field_token)[0] == 409
        assert get(assessment, reviewer_token)[0] == 409
        with engine.begin() as c:
            c.execute(text("UPDATE forest_synthetic_set_points SET x=0 WHERE organization_id=:org AND unit_id=:unit AND set_id=:set"), {"org":ORG,"unit":UNIT,"set":SET})
        other_token = issue_token(Principal(FIELD, "__other_org__", Role.FOREST_FIELD))
        assert get(workspace, other_token)[0] == 404
        with engine.begin() as c:
            c.execute(text("UPDATE forest_spatial_grants SET active=false WHERE organization_id=:org AND unit_id=:unit AND user_id=:actor"), {"org":ORG,"unit":UNIT,"actor":FIELD})
        assert get(workspace, field_token)[0] == 404
    finally:
        cleanup()
    print("Native PostGIS geometry + workspace + assessment + malformed geometry + role/scope isolation + revocation and no inherited hierarchy grants: 26/26 passed")


if __name__ == "__main__":
    main()
