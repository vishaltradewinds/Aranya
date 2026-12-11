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


def test_actor_bound_policies_separate_dossier_and_review_writes():
    from app.restricted_runtime_probe import actor_policy_sql, ACTOR_LOGINS, FIELD, REVIEWER
    field,reviewer=ACTOR_LOGINS
    f='\n'.join(actor_policy_sql(field))
    r='\n'.join(actor_policy_sql(reviewer))
    assert f"submitted_by='{FIELD}'" in f and 'review_requested_at IS NULL' in f
    assert 'GRANT INSERT ON public.forest_deployment_dossiers' in f
    assert 'public.forest_dossier_reviews' not in f
    assert f"reviewed_by='{REVIEWER}'" in r and f"d.submitted_by<>'{REVIEWER}'" in r
    assert 'd.digest=forest_dossier_reviews.digest' in r
    assert 'GRANT SELECT, INSERT ON public.forest_dossier_reviews' in r
    assert 'GRANT INSERT ON public.forest_deployment_dossiers' not in r
    assert all('current_setting' not in s and 'SET ROLE' not in s for s in (f,r))
    with pytest.raises(ValueError):
        actor_policy_sql('untrusted-login')
