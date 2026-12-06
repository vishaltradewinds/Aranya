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
    "owner_organization_invalid":"s.journey_id IS NOT NULL AND (so.id IS NULL OR so.org_type IS NULL OR so.org_type='FOREST_DEPARTMENT')",
    "authority_reference_missing":"g.authority_ref IS NULL OR length(trim(g.authority_ref))=0",
}
JOINS="""FROM commercial_task_review_grants g
LEFT JOIN users u ON u.id=g.reviewer_id
LEFT JOIN organizations ro ON ro.id=g.reviewer_org_id
LEFT JOIN work_tasks t ON t.id=g.task_id
LEFT JOIN journeys j ON j.id=t.journey_id
LEFT JOIN commercial_journey_scope s ON s.journey_id=j.id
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
