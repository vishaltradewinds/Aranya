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


from unittest.mock import MagicMock
import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.restricted_numeric_probe import (
    attest_packet, packet, OTHER_KEY, ATTESTATIONS, VERIFIER_LOGIN,
)


def test_numeric_attestation_valid_packet_and_exact_receipt():
    private=Ed25519PrivateKey.generate()
    envelope,digest=packet(KEY,SET,private,2)
    conn=MagicMock()
    conn.execute.return_value.one.return_value=(
        envelope['payload_hex'],envelope['signature_hex'],digest)
    attest_packet(conn,envelope,private.public_key().public_bytes_raw())
    assert conn.execute.call_count==2
    args=conn.execute.call_args_list[0].args
    assert f'INSERT INTO public.{ATTESTATIONS}' in str(args[0])
    assert args[1]['seq']==2 and args[1]['digest']==digest
    assert args[1]['raw']==envelope['payload_hex']
    assert args[1]['sig']==envelope['signature_hex']
    assert len({LOGIN,READER_LOGIN,VERIFIER_LOGIN})==3


def test_numeric_attestation_rejects_invalid_signature_before_sql():
    private=Ed25519PrivateKey.generate()
    envelope,_=packet(KEY,SET,private,2)
    conn=MagicMock()
    with pytest.raises(InvalidSignature):
        attest_packet(conn,{**envelope,'signature_hex':'0'*128},private.public_key().public_bytes_raw())
    conn.execute.assert_not_called()


def test_numeric_attestation_rejects_valid_signature_wrong_set_before_sql():
    private=Ed25519PrivateKey.generate()
    envelope,_=packet(OTHER_KEY,DECOY,private,2)
    conn=MagicMock()
    with pytest.raises(ValueError,match='Attestation scope mismatch'):
        attest_packet(conn,envelope,private.public_key().public_bytes_raw())
    conn.execute.assert_not_called()


def test_numeric_attestation_rejects_mismatched_existing_record():
    private=Ed25519PrivateKey.generate()
    envelope,digest=packet(KEY,SET,private,2)
    conn=MagicMock()
    conn.execute.return_value.one.return_value=(
        envelope['payload_hex'],'0'*128,digest)
    with pytest.raises(RuntimeError,match='Attestation identity conflict'):
        attest_packet(conn,envelope,private.public_key().public_bytes_raw())
