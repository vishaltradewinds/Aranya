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
from app import forest_identity_record_lab, forest_identity_consent_candidate, forest_identity_sealed_execution_lab
from app import forest_identity_login_lab, forest_identity_context_lab, forest_identity_admin_lab


@pytest.mark.parametrize("module",[
    forest_identity_record_probe,forest_identity_sealed_login_lab,
    forest_identity_record_lab,forest_identity_consent_candidate,forest_identity_sealed_execution_lab,
    forest_identity_login_lab,forest_identity_context_lab,forest_identity_admin_lab])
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


@pytest.mark.parametrize("stage",["REQUEST","APPROVE"])
def test_consent_record_returns_persisted_receipt(monkeypatch,stage):
    from types import SimpleNamespace
    from app import forest_identity_restricted_record_lab as restricted
    m=forest_identity_consent_candidate
    request=SimpleNamespace(request_id="synthetic-fi-auth-enroll")
    session=SimpleNamespace(identity_epoch=0)
    row={"request_digest":"a"*64}
    values={"request_id":request.request_id,"actor_epoch":0,
            "actor_receipt_id":"synthetic-fi-hq-enroll-"+("a" if stage=="REQUEST" else "b")}
    calls=[]
    monkeypatch.setattr(m,"consent_values",lambda *args:values)
    def persist(c,s,r,v):
        calls.append((c,s,r,v))
        return v["request_id"]
    monkeypatch.setattr(restricted,"persist",persist)
    connection=object()
    result=m.record(connection,request,stage,session,"fixture",None,"authority",1,row)
    assert calls==[(connection,stage,row,values)]
    assert result["actor_receipt_id"]==values["actor_receipt_id"]
    assert result["actor_epoch"]==values["actor_epoch"]
    assert result["authenticated_recording_observed"] is True
    assert result["production_authorized"] is False


def test_consent_record_rejects_wrong_persistence_receipt(monkeypatch):
    from types import SimpleNamespace
    from app import forest_identity_restricted_record_lab as restricted
    m=forest_identity_consent_candidate
    request=SimpleNamespace(request_id="expected")
    monkeypatch.setattr(m,"consent_values",lambda *args:{"request_id":"expected"})
    monkeypatch.setattr(restricted,"persist",lambda *args:"other")
    with pytest.raises(ValueError):
        m.record(object(),request,"REQUEST",SimpleNamespace(identity_epoch=0),
                 "fixture",None,"authority",1,{})


def test_sealed_execution_sql_contract():
    m=forest_identity_sealed_execution_lab
    assert "%" not in m.SQL
    assert "session_user IS DISTINCT FROM '"+m.ROLE+"'" in m.SQL
    assert "DELETE FROM "+m.TABLE in m.SQL
    assert "IF n<>2" in m.SQL
    assert "calculated IS DISTINCT FROM e.result_digest" in m.SQL
    assert "INSERT INTO public.forest_identity_receipts" in m.SQL
    assert "UPDATE public.users SET active=true" in m.SQL


def test_sealed_revocation_fixed_scope_and_digest_contract():
    m=forest_identity_sealed_execution_lab
    sql=m.revocation_sql()
    assert "WHERE id='"+m.REVOKE_RID+"'" in sql
    assert "q.action<>'REVOKE'" in sql
    assert "'next_epoch',1,'active',false" in sql
    assert "UPDATE public.forest_identity_epochs SET epoch=1" in sql
    assert "INSERT INTO public.forest_identity_bindings" not in sql
    assert "e.target_proof_sha256<>'not-required'" in sql
    assert "IF n<>2" in sql
    assert "calculated IS DISTINCT FROM e.result_digest" in sql


@pytest.mark.parametrize("stage,suffix",[("REQUEST","-a"),("APPROVE","-b")])
def test_sealed_recording_authority_suffix_is_fixed(stage,suffix):
    sql=forest_identity_sealed_login_lab.body(stage)
    assert "OR aid IS DISTINCT FROM ((v->>'request_id')||'"+suffix+"')" in sql
    assert "||CASE" not in sql
    assert "v->>'action'='ENROLL'" in sql
    assert "v->>'action'='REVOKE'" in sql
    assert "v->>'stage' IS DISTINCT FROM '"+stage+"'" in sql


def test_sealed_reactivation_fixed_scope_and_fresh_proof():
    m=forest_identity_sealed_execution_lab
    sql=m.reactivation_sql()
    assert "WHERE id='"+m.REACTIVATE_RID+"'" in sql
    assert "q.action<>'REACTIVATE'" in sql
    assert "'next_epoch',2,'active',true" in sql
    assert "UPDATE public.forest_identity_epochs SET epoch=2" in sql
    assert "AND epoch=1 AND last_request_id='"+m.REVOKE_RID+"'" in sql
    assert "p.action='REACTIVATE'" in sql
    assert "p.verified_at>=q.created_at" in sql
    assert "old.provider_evidence_sha256=p.provider_evidence_sha256" in sql
    assert "INSERT INTO public.forest_identity_bindings" not in sql
    assert "IF n<>2" in sql


@pytest.mark.parametrize("stage",["REQUEST","APPROVE"])
def test_sealed_recording_reactivation_fixed_scope(stage):
    sql=forest_identity_sealed_login_lab.body(stage)
    assert "v->>'request_id'='"+forest_identity_sealed_login_lab.REACTIVATE_RID+"'" in sql
    assert "v->>'action'='REACTIVATE'" in sql
    assert "x.epoch=1 AND h.after_epoch=1 AND h.action='REVOKE'" in sql


def test_sealed_session_reader_is_explicit_opt_in():
    cls=forest_identity_login_lab.RestrictedSessionLab
    assert cls(object()).sealed_fixture is False
    assert cls(object(),sealed_fixture=True).sealed_fixture is True


def test_restricted_session_check_rejects_expired_token_before_database(monkeypatch):
    import jwt
    lab=forest_identity_login_lab.RestrictedSessionLab(object())
    token=lab.token(0)
    def expired(*args,**kwargs):
        raise jwt.ExpiredSignatureError("expired fixture")
    monkeypatch.setattr(forest_identity_login_lab.jwt,"decode",expired)
    with pytest.raises(jwt.ExpiredSignatureError):
        lab.check(token,None,locked=True)


def test_contention_requires_real_database_lock_observation():
    source=inspect.getsource(forest_identity_sealed_execution_lab.qualify_contention)
    assert "pg_blocking_pids" in source
    assert "winner_pid!=loser_pid" in source
    assert 'require(blocked,' in source
    assert '"42501"' in source
    assert 'future.result(timeout=20)=="CONSUMED"' in source


def test_context_lab_never_accepts_unqualified_reader():
    with pytest.raises((RuntimeError,ValueError)):
        forest_identity_context_lab.build_app(object())


def test_context_lab_rejects_cross_actor_before_returning():
    from types import SimpleNamespace
    from app.auth import Role,Principal
    m=forest_identity_context_lab
    principal=Principal(m.TARGET,m.ORG,Role.FOREST_FIELD,0,4102444800)
    reader=SimpleNamespace(principal=lambda *args,**kwargs:principal)
    with pytest.raises(PermissionError):
        m.read_context(object(),reader,"fixture","another-user",m.ORG)
    with pytest.raises(PermissionError):
        m.read_context(object(),reader,"fixture",m.TARGET,"another-org")


def test_admin_api_fixed_request_scope():
    from dataclasses import replace
    from app.forest_identity_lifecycle import Request,Action
    m=forest_identity_admin_lab
    r=Request("synthetic-fi-auth-login-reactivate",m.ORG,m.TARGET,m.FIELD,m.A,
              "synthetic-fi-auth-login-reactivate-a",Action.REACTIVATE,1,"a"*64,1,100)
    assert m.valid_fixture(r)
    assert not m.valid_fixture(replace(r,organization_id="other"))
    assert not m.valid_fixture(replace(r,target_id=m.B))
    assert not m.valid_fixture(replace(r,action=Action.ENROLL))


def test_admin_api_requires_explicit_fixture():
    with pytest.raises((ValueError,RuntimeError)):
        forest_identity_admin_lab.build_admin_app(object(),{},None,None)


def test_admin_api_refuses_conflicting_modes():
    with pytest.raises((ValueError,RuntimeError)):
        forest_identity_admin_lab.build_admin_app(object(),{},None,None,status_only=True,governed=True)


@pytest.mark.parametrize("actor_id,state,expected",[
    ("synthetic-fi-hq-a","PREPARED",(True,False)),
    ("synthetic-fi-hq-b","PREPARED",(False,False)),
    ("synthetic-fi-hq-a","RECORDED",(False,False)),
    ("synthetic-fi-hq-b","RECORDED",(False,True)),
    ("synthetic-fi-hq-a","APPROVED",(False,False)),
    ("synthetic-fi-hq-b","EXECUTED",(False,False)),
])
def test_governed_profile_stage_eligibility(monkeypatch,actor_id,state,expected):
    from types import SimpleNamespace
    m=forest_identity_admin_lab
    calls=[]
    monkeypatch.setattr(m,"prepare_request",lambda *args:calls.append("REQUEST"))
    monkeypatch.setattr(m,"prepare_approval",lambda *args:calls.append("APPROVE"))
    r=SimpleNamespace(request_id="fixture",digest=lambda:"a"*64)
    principal=SimpleNamespace(user_id=actor_id,session_expires=123)
    result=m.governed_profile(object(),r,principal,"fixture",object(),state)
    assert (result["can_record"],result["can_approve"])==expected
    assert result["can_execute"] is False
    assert calls==(["REQUEST"] if expected[0] else ["APPROVE"] if expected[1] else [])


def test_governed_profile_preparation_denial_disables_control(monkeypatch):
    from types import SimpleNamespace
    m=forest_identity_admin_lab
    def reject(*args):raise ValueError("Denied")
    monkeypatch.setattr(m,"prepare_request",reject)
    result=m.governed_profile(object(),SimpleNamespace(digest=lambda:"a"*64),
        SimpleNamespace(user_id=m.A,session_expires=123),"fixture",object(),"PREPARED")
    assert result["can_record"] is False and result["can_approve"] is False and result["can_execute"] is False
