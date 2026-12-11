import pytest
from app.db_login_probe import PREDICATES, ROLES, TENANTS, policy_sql

@pytest.mark.parametrize('role,tenant', list(zip(ROLES,TENANTS)))
def test_exact_static_tenant_read_policies(role,tenant):
    for table in PREDICATES:
        sql=policy_sql(table,role,tenant)
        assert sql.startswith(f'CREATE POLICY {role}_read ON public.{table} FOR SELECT TO {role} USING (')
        assert "'"+tenant+"'" in sql
        assert 'current_setting' not in sql and 'WITH CHECK' not in sql

@pytest.mark.parametrize('table,role,tenant', [('lots',ROLES[0],TENANTS[0]),('users',ROLES[0],TENANTS[1]),('users','aranya_lab',TENANTS[0]),('users',ROLES[0],"x' OR true --")])
def test_unknown_scope_refused(table,role,tenant):
    with pytest.raises(ValueError,match='Unknown policy scope'):
        policy_sql(table,role,tenant)


def test_read_scope_excludes_legacy_and_mutation_tables():
    assert len(PREDICATES)==10
    assert not {'lots','wildfire_review_decisions','forest_dossier_reviews'} & PREDICATES.keys()
    for table in ('virtual_device_provision_records','virtual_signed_events'):
        assert 'public.virtual_device_keys' in PREDICATES[table]


def test_static_beat_and_set_scope():
    from app.db_login_probe import UNIT, SET
    for role,tenant in zip(ROLES,TENANTS):
        for table in ('forest_units','forest_context_grants','forest_asu_sets',
                      'forest_asu_set_grants','forest_device_admin_grants',
                      'virtual_device_keys','virtual_device_provision_records','virtual_signed_events'):
            sql=policy_sql(table,role,tenant)
            assert "'"+UNIT+"'" in sql
            if table not in ('forest_units','forest_context_grants'):
                assert "'"+SET+"'" in sql
        assert "'"+UNIT+"'" not in policy_sql('users',role,tenant)
