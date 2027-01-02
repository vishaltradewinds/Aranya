"""Inspect actual registered routes and HTTP denial in fresh synthetic processes."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = """
from fastapi.testclient import TestClient
from app.main import app
from app.auth import Principal, Role, issue_token
from app.db import RUNTIME

paths=set(app.openapi()['paths'])
forest={p for p in paths if p.startswith(('/api/v1/forest/', '/api/v1/wildfire/', '/api/v1/virtual-lab/'))}
economy={p for p in paths if p.startswith('/api/v1/') and not p.startswith('/api/v1/platform/')}-forest
assert bool(forest) == RUNTIME.forest_enabled, sorted(forest)
assert bool(economy) == RUNTIME.economy_enabled, sorted(economy)
assert '/health/ready' in paths
headers={'Authorization':'Bearer '+issue_token(Principal('fixture','fixture',Role.ADMIN))}
with TestClient(app) as client:
    assert client.get('/health/live').status_code==200
    if not RUNTIME.forest_enabled:
        assert client.get('/api/v1/forest/units/fixture/context',headers=headers).status_code==404
        assert client.get('/api/v1/wildfire/units/fixture/observations',headers=headers).status_code==404
        assert client.post('/api/v1/virtual-lab/units/fixture/telemetry',json={},headers=headers).status_code==404
    if not RUNTIME.economy_enabled:
        assert client.get('/api/v1/lots/fixture',headers=headers).status_code==404
        assert client.get('/api/v1/networks',headers=headers).status_code==404
        assert client.get('/api/v1/ai/health',headers=headers).status_code==404
        assert client.post('/api/v1/journeys',json={},headers=headers).status_code==404
    if RUNTIME.forest_enabled:
        assert client.get('/api/v1/forest/units/fixture/context').status_code==401
    if RUNTIME.economy_enabled:
        assert client.get('/api/v1/lots/fixture').status_code==401
"""

@pytest.mark.parametrize("domain", ["forest", "economy", "combined_lab"])
def test_actual_profile_routes(domain, tmp_path):
    env={**os.environ, "ARANYA_ENV":"test","ARANYA_SIMULATION":"true",
         "ARANYA_INTEGRATED_LAB":"false","ARANYA_ALLOW_CREATE_ALL":"false",
         "ARANYA_APPLICATION_DOMAIN":domain,
         "ARANYA_JWT_SECRET":"synthetic-domain-profile-key-not-for-deployment",
         "DATABASE_URL":"sqlite:///"+str(tmp_path/"profile.db")}
    result=subprocess.run([sys.executable,"-c",SCRIPT],
        cwd=Path(__file__).resolve().parent.parent, env=env,
        capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stderr
