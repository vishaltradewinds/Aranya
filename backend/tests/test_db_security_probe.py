from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
from sqlalchemy.exc import DBAPIError
from app.db_security_probe import expect_sqlstate, identity, PREDICATES, COUNTS


def test_expected_native_rejection_recovers_savepoint():
    c = MagicMock()
    c.execute.side_effect = DBAPIError('statement', {}, SimpleNamespace(sqlstate='42501'))
    expect_sqlstate(c, 'SELECT 1', '42501')
    c.begin_nested.return_value.rollback.assert_called_once()


@pytest.mark.parametrize('state', ['42P01', '55P03', None])
def test_wrong_rejection_is_not_security_success(state):
    c = MagicMock()
    c.execute.side_effect = DBAPIError('statement', {}, SimpleNamespace(sqlstate=state))
    with pytest.raises(RuntimeError, match='Unexpected database rejection'):
        expect_sqlstate(c, 'SELECT 1', '42501')
    c.begin_nested.return_value.rollback.assert_called_once()


def test_unexpected_sql_success_fails_closed():
    c = MagicMock()
    with pytest.raises(RuntimeError, match='unexpectedly succeeded'):
        expect_sqlstate(c, 'SELECT 1', '42501')
    c.begin_nested.return_value.rollback.assert_called_once()


@pytest.mark.parametrize('values', [('production','aranya_lab','aranya_lab'),('aranya_lab','owner','aranya_lab'),('aranya_lab','aranya_lab','owner')])
def test_wrong_database_identity_refused(values):
    c = MagicMock()
    c.execute.return_value.one.return_value = values
    with pytest.raises(RuntimeError, match='Wrong lab database identity'):
        identity(c)
    assert c.execute.call_count == 1


@pytest.mark.parametrize('version,allowed', [('160000',True),('169999',True),('150009',False),('170000',False)])
def test_postgres_version_gate(version,allowed):
    c = MagicMock()
    c.execute.return_value.one.return_value = ('aranya_lab','aranya_lab','aranya_lab')
    c.execute.return_value.scalar_one.return_value = version
    if allowed:
        identity(c)
    else:
        with pytest.raises(RuntimeError, match='PostgreSQL 16 required'):
            identity(c)


def test_closed_policy_coverage():
    assert len(PREDICATES) == 6
    assert all(len(x)==len(PREDICATES) for x in COUNTS)
    assert 'public.virtual_device_keys' in PREDICATES['virtual_signed_events']
    assert 'public.wildfire_observations' in PREDICATES['wildfire_review_decisions']
