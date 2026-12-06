"""Read-only commercial identity lifecycle readiness, not an authority issuer.

No user identifiers, credential material, or grant references in output.
Native execution is restricted to the disposable PostgreSQL 16 lab.
"""
import json
from sqlalchemy import text

from .auth import Role, FOREST_ROLES

# Explicit inventory: current schema has no qualified lifecycle mediation.
WRITE_DEPENDENCIES = (
    ("users","id","INSERT"), ("users","organization_id","INSERT"),
    ("users","name","INSERT"), ("users","role","INSERT"),
    ("users","active","INSERT"), ("users","created_at","INSERT"),
    ("users","organization_id","UPDATE"), ("users","role","UPDATE"),
    ("users","active","UPDATE"),
    ("commercial_task_review_grants","task_id","INSERT"),
    ("commercial_task_review_grants","reviewer_id","INSERT"),
    ("commercial_task_review_grants","reviewer_org_id","INSERT"),
    ("commercial_task_review_grants","active","INSERT"),
    ("commercial_task_review_grants","authority_ref","INSERT"),
    ("commercial_task_review_grants","active","UPDATE"),
    ("commercial_task_review_grants","authority_ref","UPDATE"),
)

CANONICAL_TABLES=("epochs","authorities","requests","approvals","execution_receipts","bindings","enrollment_proofs")

def assess_canonical(connection):
    """Aggregate schema coverage; neither grants nor identity data are emitted."""
    counts={name:connection.execute(text("SELECT count(*) FROM commercial_identity_"+name)).scalar_one()
            for name in CANONICAL_TABLES}
    missing=connection.execute(text("""
        SELECT count(*) FROM users u JOIN organizations o ON o.id=u.organization_id
        LEFT JOIN commercial_identity_epochs e ON e.user_id=u.id
        WHERE u.active=true AND o.org_type='COMMERCIAL' AND e.user_id IS NULL
    """)).scalar_one()
    groups=connection.execute(text("""
        SELECT g.organization_id,g.scope,g.authority_ref,count(DISTINCT g.user_id) AS n
        FROM commercial_identity_authorities g
        JOIN users u ON u.id=g.user_id AND u.organization_id=g.organization_id
        JOIN organizations o ON o.id=g.organization_id
        JOIN commercial_identity_epochs e ON e.user_id=u.id
        WHERE u.active=true AND u.role='ADMIN' AND o.org_type='COMMERCIAL'
          AND g.active=true AND g.valid_from<=CURRENT_TIMESTAMP AND g.valid_until>CURRENT_TIMESTAMP
          AND length(trim(g.authority_ref))>0
        GROUP BY g.organization_id,g.scope,g.authority_ref
    """)).mappings().all()
    pairs={scope:sum(g["n"]>=2 for g in groups if g["scope"]==scope)
           for scope in ("INVITE","ACTIVATE","REVOKE")}
    paired_orgs=len({g["organization_id"] for g in groups if g["n"]>=2})
    ineligible=connection.execute(text("""
        SELECT count(*) FROM commercial_identity_authorities g
        LEFT JOIN users u ON u.id=g.user_id
        LEFT JOIN organizations o ON o.id=g.organization_id
        LEFT JOIN commercial_identity_epochs e ON e.user_id=u.id
        WHERE g.active=true AND (u.id IS NULL OR u.active=false OR u.role<>'ADMIN'
          OR u.organization_id<>g.organization_id OR o.id IS NULL OR o.org_type<>'COMMERCIAL'
          OR e.user_id IS NULL OR g.valid_from>CURRENT_TIMESTAMP OR g.valid_until<=CURRENT_TIMESTAMP
          OR length(trim(g.authority_ref))=0)
    """)).scalar_one()
    binding_issues=connection.execute(text("""
        SELECT count(*) FROM commercial_identity_bindings b
        JOIN users u ON u.id=b.user_id
        LEFT JOIN commercial_identity_requests r ON r.id=b.request_id
        LEFT JOIN commercial_identity_execution_receipts x ON x.request_id=b.request_id
        LEFT JOIN commercial_identity_enrollment_proofs p ON p.request_id=b.request_id
        WHERE r.id IS NULL OR r.action<>'INVITE' OR r.target_id<>b.user_id
          OR r.organization_id<>u.organization_id OR r.identity_binding IS NULL OR r.identity_binding<>b.binding
          OR x.request_id IS NULL OR x.target_id<>b.user_id OR x.before_epoch IS NOT NULL OR x.after_epoch<>0
          OR p.request_id IS NULL OR p.binding<>b.binding
    """)).scalar_one()
    direct=None
    if connection.dialect.name=="postgresql":
        direct=sum(bool(connection.execute(text("""
            SELECT has_any_column_privilege(current_user,:relation,'INSERT')
                OR has_any_column_privilege(current_user,:relation,'UPDATE')
                OR has_table_privilege(current_user,:relation,'DELETE')
                OR has_table_privilege(current_user,:relation,'TRUNCATE')
        """),{"relation":"public.commercial_identity_"+name}).scalar_one()) for name in CANONICAL_TABLES)
    return {"canonical_record_counts":counts,"active_commercial_missing_epoch":missing,
            "current_authority_pair_groups_by_scope":pairs,"organizations_with_current_authority_pair":paired_orgs,
            "ineligible_active_identity_authorities":ineligible,"inconsistent_enrollment_bindings":binding_issues,
            "canonical_tables_with_direct_write_privilege":direct,
            "production_authorized":False}

def assess(connection):
    commercial_roles={r.value for r in Role if r not in FOREST_ROLES}
    organizations=connection.execute(text("""
        SELECT o.id, COUNT(u.id) AS admins FROM organizations o
        LEFT JOIN users u ON u.organization_id=o.id AND u.active=true AND u.role='ADMIN'
        WHERE o.org_type <> 'FOREST_DEPARTMENT' GROUP BY o.id
    """)).mappings().all()
    identities=connection.execute(text("""
        SELECT o.org_type,u.role,u.active,COUNT(*) AS n
        FROM users u JOIN organizations o ON o.id=u.organization_id
        GROUP BY o.org_type,u.role,u.active
    """)).mappings().all()
    active_commercial=sum(r["n"] for r in identities if r["active"] and r["org_type"]!="FOREST_DEPARTMENT"
                          and r["role"] in commercial_roles)
    mismatches=sum(r["n"] for r in identities if r["active"] and (
        (r["org_type"]=="FOREST_DEPARTMENT" and r["role"] in commercial_roles) or
        (r["org_type"]!="FOREST_DEPARTMENT" and r["role"] not in commercial_roles)))
    # Count only existing grants; eligibility is not independent authority.
    rows=connection.execute(text("""
        SELECT COUNT(*) AS n,
            COALESCE(SUM(CASE WHEN g.active=true THEN 1 ELSE 0 END),0) AS active,
            COALESCE(SUM(CASE WHEN g.active=true AND
                (u.id IS NULL OR u.active=false OR u.role<>'COMPLIANCE'
                 OR u.organization_id<>g.reviewer_org_id OR ro.id IS NULL
                 OR ro.org_type='FOREST_DEPARTMENT' OR s.journey_id IS NULL
                 OR j.stakeholder_id<>s.owner_id OR s.owner_id=g.reviewer_id
                 OR s.organization_id=g.reviewer_org_id OR so.id IS NULL
                 OR so.org_type='FOREST_DEPARTMENT' OR length(trim(g.authority_ref))=0)
                THEN 1 ELSE 0 END),0) AS ineligible
        FROM commercial_task_review_grants g
        LEFT JOIN users u ON u.id=g.reviewer_id
        LEFT JOIN organizations ro ON ro.id=g.reviewer_org_id
        LEFT JOIN work_tasks t ON t.id=g.task_id
        LEFT JOIN journeys j ON j.id=t.journey_id
        LEFT JOIN commercial_journey_scope s ON s.journey_id=j.id
        LEFT JOIN organizations so ON so.id=s.organization_id
    """)).mappings().one()
    eligible_admins=sum(r["admins"] for r in organizations)
    paired=sum(r["admins"]>=2 for r in organizations)
    direct=None
    if connection.dialect.name=="postgresql":
        direct=sum(bool(connection.execute(text(
            "SELECT has_column_privilege(current_user,:relation,:column,:privilege)"
        ),{"relation":"public."+table,"column":column,"privilege":privilege}).scalar_one())
            for table,column,privilege in WRITE_DEPENDENCIES)
    return {**assess_canonical(connection),"commercial_organizations":len(organizations),"active_commercial_identities":active_commercial,
            "eligible_admin_candidates":eligible_admins,"organizations_with_two_admin_candidates":paired,
            "active_domain_role_mismatches":mismatches,"review_grants":rows["n"],
            "active_review_grants":rows["active"],"ineligible_active_review_grants":rows["ineligible"],
            "identity_write_dependencies":len(WRITE_DEPENDENCIES),"current_connection_direct_write_dependencies":direct,
            "readiness":"HOLD_NO_EXISTING_DUAL_CONTROL_PAIR" if paired==0 else "HOLD_LIFECYCLE_AUTHORITY_NOT_QUALIFIED",
            "independent_admin_authority_verified":False,"durable_token_revocation_qualified":False,
            "production_authorized":False}

def main():
    from .db import engine,RUNTIME
    from .db_security_probe import identity,require
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and engine.dialect.name=="postgresql","Disposable commercial lab required")
    with engine.connect() as c:
        with c.begin():
            c.execute(text("SET TRANSACTION READ ONLY"))
            identity(c)
            require(c.execute(text("SHOW transaction_read_only")).scalar_one()=="on","Read-only transaction required")
            report=assess(c)
            require(report["production_authorized"] is False,"Invalid readiness authority")
    print(json.dumps({"commercial_identity_readiness":report,"read_only_transaction":True},sort_keys=True))

if __name__=="__main__":
    main()
