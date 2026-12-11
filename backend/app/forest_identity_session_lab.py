"""Rollback-only fixture session projection; not an enabled identity resolver.

A fixed SECURITY DEFINER function exposes one fictional account and current
epoch to a disposable NOLOGIN role. No permission to execute lifecycle writes,
no token issuance in this module, no production issuer or runtime route.
"""
from sqlalchemy import text
from .auth import Role, FOREST_ROLES
from .db import RUNTIME
from .db_security_probe import identity, require, scalar, expect_sqlstate
from .managed_identity_token import CurrentIdentity

ROLE="aranya_fixture_fi_session_reader"
FN="public.aranya_fixture_fi_resolve"
ORG="synthetic-fi-org"
TARGET="synthetic-fi-target"
TABLES=("users","organizations","forest_identity_authorities","forest_identity_requests",
        "forest_identity_approvals","forest_identity_receipts","forest_identity_bindings",
        "forest_identity_proofs","forest_identity_epochs")

SQL="""
SELECT u.id::text,u.organization_id::text,u.role::text,e.epoch
FROM public.users u
JOIN public.organizations o ON o.id=u.organization_id
JOIN public.forest_identity_epochs e ON e.user_id=u.id
JOIN public.forest_identity_bindings b ON (b.user_id,b.binding_sha256)=(e.user_id,e.binding_sha256)
JOIN public.forest_identity_receipts initial ON (initial.request_id,initial.target_id,initial.action)=(b.request_id,b.user_id,b.action)
JOIN public.forest_identity_requests ir ON ir.id=initial.request_id
JOIN public.forest_identity_receipts x ON (x.request_id,x.target_id,x.after_epoch)=(e.last_request_id,e.user_id,e.epoch)
JOIN public.forest_identity_requests r ON r.id=x.request_id
JOIN public.forest_identity_approvals a ON (a.request_id,a.request_digest)=(r.id,r.request_digest)
JOIN public.forest_identity_proofs p ON (p.request_id,p.user_id,p.binding_sha256,p.action)=(r.id,u.id,b.binding_sha256,r.action)
WHERE p_user='synthetic-fi-target' AND p_org='synthetic-fi-org'
  AND u.id=p_user AND u.organization_id=p_org AND u.active
  AND o.org_type='FOREST_DEPARTMENT'
  AND b.action='ENROLL' AND initial.after_epoch=0 AND initial.before_epoch IS NULL
  AND ir.organization_id=u.organization_id AND ir.target_id=u.id
  AND ir.target_role=u.role AND ir.binding_sha256=b.binding_sha256
  AND ir.request_digest=initial.request_digest
  AND r.organization_id=u.organization_id AND r.target_id=u.id AND r.target_role=u.role
  AND r.binding_sha256=b.binding_sha256 AND r.request_digest=x.request_digest
  AND r.action=x.action AND x.before_epoch IS NOT DISTINCT FROM r.expected_epoch
  AND ((e.epoch=0 AND x.action='ENROLL') OR (e.epoch>0 AND x.action='REACTIVATE'))
  AND a.approver_id<>r.initiator_id AND a.approver_id<>r.target_id
  AND NOT p.revoked AND p.verified_at<=extract(epoch FROM pg_catalog.clock_timestamp())
  AND p.valid_until>extract(epoch FROM pg_catalog.clock_timestamp())
  AND p.provider_evidence_sha256 ~ '^[0-9a-f]{64}$'
  AND e.epoch BETWEEN 0 AND 2147483647
  AND (SELECT count(*) FROM public.forest_identity_receipts h WHERE h.target_id=u.id)=e.epoch+1
  AND (SELECT max(h.after_epoch) FROM public.forest_identity_receipts h WHERE h.target_id=u.id)=e.epoch
  AND NOT EXISTS (
    SELECT 1 FROM public.forest_identity_receipts h
    JOIN public.forest_identity_requests hr ON hr.id=h.request_id
    WHERE h.target_id=u.id AND
      (hr.organization_id<>u.organization_id OR hr.target_role<>u.role OR hr.binding_sha256<>b.binding_sha256
       OR h.before_epoch IS DISTINCT FROM hr.expected_epoch
       OR h.action<>CASE WHEN h.after_epoch=0 THEN 'ENROLL'
                         WHEN mod(h.after_epoch,2)=1 THEN 'REVOKE' ELSE 'REACTIVATE' END))
"""

def guard(c):
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and c.dialect.name=="postgresql" and c.in_transaction(),"Disposable integrated lab required")

def install(c):
    guard(c)
    identity(c)
    require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:role",{"role":ROLE})==0,"Fixture role exists")
    require(scalar(c,"SELECT to_regprocedure('public.aranya_fixture_fi_resolve(text,text)') IS NULL"),"Fixture routine exists")
    c.exec_driver_sql(f"CREATE ROLE {ROLE} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
    c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {ROLE}")
    # Explicitly fully qualified table names and pg_catalog-only search path.
    c.exec_driver_sql(f"""CREATE FUNCTION {FN}(p_user text,p_org text)
        RETURNS TABLE(user_id text,organization_id text,role text,epoch bigint)
        LANGUAGE sql SECURITY DEFINER VOLATILE SET search_path=pg_catalog
        AS $fi_projection$ {SQL} $fi_projection$""")
    c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {FN}(text,text) FROM PUBLIC")
    c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {FN}(text,text) TO {ROLE}")
    require(scalar(c,"""SELECT NOT EXISTS (
        SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
        WHERE p.oid=to_regprocedure(:fn) AND a.grantee=0 AND a.privilege_type='EXECUTE')""",
        {"fn":FN+"(text,text)"}),"Public routine execution granted")

def resolve(c,user,org,domain):
    guard(c)
    if domain!="forest" or user!=TARGET or org!=ORG:
        return None
    require(scalar(c,"SELECT current_user")==ROLE,"Restricted fixture role required")
    row=c.execute(text(f"SELECT * FROM {FN}(:user,:org)"),{"user":user,"org":org}).mappings().one_or_none()
    if row is None:return None
    role=Role(row["role"])
    if role not in FOREST_ROLES or type(row["epoch"]) is not int:return None
    return CurrentIdentity(row["user_id"],row["organization_id"],role,"forest",row["epoch"],True)

def check_privileges(c):
    guard(c)
    require(scalar(c,"SELECT current_user")==ROLE,"Restricted fixture role required")
    for table in TABLES:
        expect_sqlstate(c,f"SELECT * FROM public.{table}","42501")
        expect_sqlstate(c,f"DELETE FROM public.{table} WHERE false","42501")
    require(c.execute(text(f"SELECT * FROM {FN}('other','synthetic-fi-org')")).first() is None,"Foreign account exposed")
    require(c.execute(text(f"SELECT * FROM {FN}('synthetic-fi-target','other')")).first() is None,"Foreign organization exposed")
