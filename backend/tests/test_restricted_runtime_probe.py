from unittest.mock import MagicMock
import pytest
from app.restricted_runtime_probe import policy_sql, install, TABLES, LOCK_TABLES, ROLE, ORG

@pytest.mark.parametrize('table',TABLES)
def test_exact_tenant_policy_and_narrow_privilege(table):
    sql='\n'.join(policy_sql(table))
    assert f"'{ORG}'" in sql and f' TO {ROLE}' in sql
    assert 'ENABLE ROW LEVEL SECURITY' in sql and 'FOR SELECT' in sql
    assert 'GRANT ALL' not in sql and 'GRANT DELETE' not in sql
    if table in LOCK_TABLES:
        assert 'UPDATE (probe_lock_marker)' in sql and 'CHECK (probe_lock_marker=false)' in sql
        assert 'GRANT INSERT' not in sql and 'WITH CHECK' in sql
    else:
        assert 'GRANT INSERT' in sql and 'FOR INSERT' in sql
        assert ('UPDATE (review_requested_at)' in sql)==(table=='forest_deployment_dossiers')

@pytest.mark.parametrize('table',['virtual_signed_events','users; DROP TABLE users',''])
def test_unknown_table_denied(table):
    with pytest.raises(ValueError): policy_sql(table)

@pytest.mark.parametrize('password',['short','x'*48,"'"*48])
def test_invalid_password_never_connects(password):
    engine=MagicMock()
    with pytest.raises(RuntimeError,match='Invalid ephemeral credential'):install(engine,password)
    engine.begin.assert_not_called()


@pytest.mark.parametrize('table',TABLES)
def test_restricted_write_beat_scope(table):
    from app.restricted_runtime_probe import UNIT
    sql=policy_sql(table)
    if table in ('organizations','users'):
        assert all(f"'{UNIT}'" not in s for s in sql)
    else:
        column='id' if table=='forest_units' else 'unit_id'
        policies=[s for s in sql if s.startswith('CREATE POLICY')]
        assert policies and all(f"{column} = '{UNIT}'" in s for s in policies)
        for statement in policies:
            if 'WITH CHECK' in statement:
                assert f"{column} = '{UNIT}'" in statement.split('WITH CHECK',1)[1]
