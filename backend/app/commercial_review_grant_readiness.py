"""Aggregate reviewer-grant reconciliation, never an authority or mutation service."""
from sqlalchemy import text

# Flags may overlap. Current eligibility does not prove historical authorization.
REASONS={
    "reviewer_missing":"u.id IS NULL",
    "reviewer_inactive":"u.id IS NOT NULL AND u.active IS NOT TRUE",
    "reviewer_role_invalid":"u.id IS NOT NULL AND (u.role IS NULL OR u.role<>'COMPLIANCE')",
    "reviewer_membership_mismatch":"u.id IS NOT NULL AND (u.organization_id IS NULL OR u.organization_id<>g.reviewer_org_id)",
    "reviewer_organization_invalid":"ro.id IS NULL OR ro.org_type IS NULL OR ro.org_type='FOREST_DEPARTMENT'",
    "task_scope_missing":"t.id IS NULL OR j.id IS NULL OR s.journey_id IS NULL",
    "journey_owner_mismatch":"s.journey_id IS NOT NULL AND (j.stakeholder_id IS NULL OR j.stakeholder_id<>s.owner_id)",
    "self_review":"s.owner_id=g.reviewer_id",
    "same_organization_review":"s.organization_id=g.reviewer_org_id",
    "owner_missing":"s.journey_id IS NOT NULL AND journey_owner.id IS NULL",
    "owner_inactive":"s.journey_id IS NOT NULL AND journey_owner.id IS NOT NULL AND journey_owner.active IS NOT TRUE",
    "owner_membership_mismatch":"s.journey_id IS NOT NULL AND journey_owner.id IS NOT NULL AND (journey_owner.organization_id IS NULL OR journey_owner.organization_id<>s.organization_id)",
    "owner_organization_invalid":"s.journey_id IS NOT NULL AND (so.id IS NULL OR so.org_type IS NULL OR so.org_type='FOREST_DEPARTMENT')",
    "authority_reference_missing":"g.authority_ref IS NULL OR length(trim(g.authority_ref))=0",
}
JOINS="""FROM commercial_task_review_grants g
LEFT JOIN users u ON u.id=g.reviewer_id
LEFT JOIN organizations ro ON ro.id=g.reviewer_org_id
LEFT JOIN work_tasks t ON t.id=g.task_id
LEFT JOIN journeys j ON j.id=t.journey_id
LEFT JOIN commercial_journey_scope s ON s.journey_id=j.id
LEFT JOIN users journey_owner ON journey_owner.id=s.owner_id
LEFT JOIN organizations so ON so.id=s.organization_id"""

def assess_review_grants(connection):
    flags=",\n".join(f"CASE WHEN ({predicate}) THEN 1 ELSE 0 END AS {key}" for key,predicate in REASONS.items())
    invalid=" OR ".join(f"{name}=1" for name in REASONS)
    reason_counts=",\n".join(f"COALESCE(SUM(CASE WHEN active=true THEN {name} ELSE 0 END),0) AS {name}" for name in REASONS)
    row=connection.execute(text(f"""
        WITH classified AS (
          SELECT g.active, {flags}
          {JOINS}
        )
        SELECT count(*) AS total,
          COALESCE(SUM(CASE WHEN active=true THEN 1 ELSE 0 END),0) AS active,
          COALESCE(SUM(CASE WHEN active=true AND ({invalid}) THEN 1 ELSE 0 END),0) AS ineligible,
          {reason_counts}
        FROM classified
    """)).mappings().one()
    receipts=connection.execute(text("""
        SELECT count(*) AS total,
          COALESCE(SUM(CASE WHEN g.task_id IS NULL THEN 1 ELSE 0 END),0) AS missing_grant,
          COALESCE(SUM(CASE WHEN g.task_id IS NOT NULL AND g.active IS NOT TRUE THEN 1 ELSE 0 END),0) AS inactive_grant,
          COALESCE(SUM(CASE WHEN g.task_id IS NOT NULL AND
             (g.reviewer_org_id<>r.reviewer_org_id OR g.authority_ref<>r.authority_ref)
             THEN 1 ELSE 0 END),0) AS changed_reference
        FROM commercial_outcome_reviews r
        LEFT JOIN commercial_task_review_grants g
          ON g.task_id=r.task_id AND g.reviewer_id=r.reviewer_id
    """)).mappings().one()
    return {"review_grants":row["total"],"active_review_grants":row["active"],
        "ineligible_active_review_grants":row["ineligible"],
        "active_grants_passing_structural_checks":row["active"]-row["ineligible"],
        "review_grant_eligibility_reason_counts":{key:row[key] for key in REASONS},
        "historical_review_receipts":dict(receipts),
        "historical_receipt_validity_determined":False,
        "grant_authority_verified":False,"grant_mutation_authorized":False}


def assess_documentary_linkage(connection):
    """Read-only structural reconciliation. No inference of historical authority.

    A later revocation is not evidence against a prior review. An exact
    relational match is not evidence of statutory authority or physical work.
    Missing migrated tables are an error, not an empty/healthy report.
    """
    row=connection.execute(text("""
        WITH classified AS (
          SELECT d.outcome_id,l.outcome_id AS linked,
            CASE WHEN l.outcome_id IS NOT NULL AND q.id IS NOT NULL AND x.request_id IS NOT NULL
              AND l.task_id=d.task_id AND l.reviewer_id=d.reviewer_id
              AND l.authority_ref=d.authority_ref AND l.grant_action='ISSUE'
              AND q.reviewer_org=d.reviewer_org_id
              AND l.grant_version BETWEEN 1 AND 2147483647 AND length(l.grant_digest)=64
              THEN 1 ELSE 0 END AS exact_binding,
            CASE WHEN l.outcome_id IS NOT NULL AND g.task_id IS NOT NULL AND g.active IS NOT TRUE
              THEN 1 ELSE 0 END AS current_inactive,
            CASE WHEN l.outcome_id IS NOT NULL AND v.version>l.grant_version THEN 1 ELSE 0 END AS newer_version,
            CASE WHEN l.outcome_id IS NOT NULL AND v.task_id IS NULL THEN 1 ELSE 0 END AS missing_current_version
          FROM commercial_outcome_reviews d
          LEFT JOIN commercial_review_grant_documentary_links l ON l.outcome_id=d.outcome_id
          LEFT JOIN commercial_review_grant_requests q
            ON q.id=l.request_id AND q.action=l.grant_action AND q.authority_ref=l.authority_ref
          LEFT JOIN commercial_review_grant_receipts x
            ON x.request_id=l.request_id AND x.task_id=l.task_id AND x.reviewer_id=l.reviewer_id
             AND x.after_version=l.grant_version AND x.after_digest=l.grant_digest
          LEFT JOIN commercial_review_grant_versions v ON v.task_id=l.task_id AND v.reviewer_id=l.reviewer_id
          LEFT JOIN commercial_task_review_grants g ON g.task_id=l.task_id AND g.reviewer_id=l.reviewer_id
        )
        SELECT count(*) AS documentary_receipts,
          COALESCE(SUM(CASE WHEN linked IS NULL THEN 1 ELSE 0 END),0) AS unlinked_receipts,
          COALESCE(SUM(CASE WHEN linked IS NOT NULL THEN 1 ELSE 0 END),0) AS linked_receipts,
          COALESCE(SUM(exact_binding),0) AS exact_structural_bindings,
          COALESCE(SUM(CASE WHEN linked IS NOT NULL AND exact_binding=0 THEN 1 ELSE 0 END),0) AS inconsistent_bindings,
          COALESCE(SUM(current_inactive),0) AS linked_current_grant_inactive,
          COALESCE(SUM(newer_version),0) AS linked_newer_current_version,
          COALESCE(SUM(missing_current_version),0) AS linked_missing_current_version
        FROM classified
    """)).mappings().one()
    orphaned=connection.execute(text("""
        SELECT count(*) FROM commercial_review_grant_documentary_links l
        LEFT JOIN commercial_outcome_reviews d ON d.outcome_id=l.outcome_id
        WHERE d.outcome_id IS NULL
    """)).scalar_one()
    return {**dict(row),"orphaned_links":orphaned,
            "historical_authority_verified":False,"legacy_backfill_authorized":False,
            "production_authorized":False}
