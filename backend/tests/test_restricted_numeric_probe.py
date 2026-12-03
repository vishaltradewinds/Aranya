"""Import and policy-shape regression for the native telemetry proof."""
from app.restricted_numeric_probe import (
    numeric_receipt_predicate, policies, LOGIN, READER_LOGIN, KEY, SET, DECOY,
    prove_insert_boundary, prove_reader_boundary,
)


def test_numeric_probe_import_and_scope():
    predicate=numeric_receipt_predicate()
    assert "^[0-9a-f]+$" in predicate
    assert "^[0-9a-f]{128}$" in predicate
    assert "^[0-9a-f]{64}$" in predicate
    assert 'pg_catalog.sha256' in predicate
    assert f"'{SET}'" in predicate and f"'{DECOY}'" not in predicate
    assert "key_id'=key_id" in predicate
    assert f"'{KEY}'" in policies()['virtual_device_keys']
    assert LOGIN != READER_LOGIN
    assert callable(prove_insert_boundary) and callable(prove_reader_boundary)
