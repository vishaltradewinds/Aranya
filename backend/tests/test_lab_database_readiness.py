"""Lab startup contract: the temporary init socket is not readiness."""
from pathlib import Path

import yaml


def test_database_health_requires_authenticated_tcp_query():
    compose=yaml.safe_load((Path(__file__).resolve().parents[2]/"compose.lab.yml").read_text())
    health=compose["services"]["db"]["healthcheck"]["test"]
    assert health[0]=="CMD-SHELL"
    command=health[1]
    assert 'PGPASSWORD="$${POSTGRES_PASSWORD}"' in command
    assert 'psql -h 127.0.0.1 -p 5432' in command
    assert '-U "$${POSTGRES_USER}"' in command
    assert '-d "$${POSTGRES_DB}"' in command
    assert "-v ON_ERROR_STOP=1" in command
    assert "-c 'SELECT 1' | grep -qx 1" in command
    assert "pg_isready" not in command
    assert compose["services"]["migrate"]["depends_on"]["db"]["condition"]=="service_healthy"
