"""Offline scope regression for the unmounted native probes.

Importing these modules must not execute their database probes. The symbol
table checks nested callbacks as well as top-level functions, catching names
lost when extracting fixture helpers. This is not native SQL acceptance.
"""
import builtins
import inspect
import symtable

import pytest

from app import forest_identity_record_probe, forest_identity_sealed_login_lab
from app import forest_identity_record_lab, forest_identity_consent_candidate


@pytest.mark.parametrize("module",[
    forest_identity_record_probe,forest_identity_sealed_login_lab,
    forest_identity_record_lab,forest_identity_consent_candidate])
def test_probe_global_references_resolve(module):
    source=inspect.getsource(module)
    table=symtable.symtable(source,inspect.getfile(module),"exec")
    allowed=set(vars(module)) | set(vars(builtins))
    unresolved=[]
    def visit(scope):
        if scope.get_type()!="module":
            for symbol in scope.get_symbols():
                if symbol.is_referenced() and symbol.is_global() and symbol.get_name() not in allowed:
                    unresolved.append((scope.get_name(),scope.get_lineno(),symbol.get_name()))
        for child in scope.get_children():visit(child)
    visit(table)
    assert unresolved==[]


def test_bootstrap_roots_are_explicit_and_distinct():
    roots=forest_identity_record_probe.ROOTS
    assert roots==("synthetic-fi-root-a","synthetic-fi-root-b")
    assert not set(roots)&{forest_identity_record_lab.A,forest_identity_record_lab.B,forest_identity_record_lab.TARGET}


@pytest.mark.parametrize("stage",["REQUEST","APPROVE"])
def test_sealed_body_avoids_driver_placeholder_and_raw_caller(stage):
    m=forest_identity_sealed_login_lab
    sql=m.body(stage)
    assert "%" not in sql
    assert f"session_user IS DISTINCT FROM '{m.CALLERS[stage]}'" in sql
    assert "DELETE FROM public.aranya_fixture_fi_record_envelopes" in sql
    assert "RETURN "+m.FUNCTIONS[stage]+"(r,v)" in sql
