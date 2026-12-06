"""Disposable SQLite transaction contract, not a production execution adapter.

Uses canonical users and organizations plus lab-only authority, version and
approval tables. Never install these tables or call this from an API.
"""
from sqlalchemy import text
from .commercial_identity_lifecycle import (
    Approval, AuthoritySnapshot, TargetSnapshot, validate,
)


def execute_lab_transition(connection, request, *, now):
    if (connection.dialect.name != "sqlite"
            or connection.engine.url.database != ":memory:"
            or not connection.in_transaction()):
        raise RuntimeError("Disposable in-memory transaction required")

    def one(sql, **params):
        row = connection.execute(text(sql), params).mappings().one_or_none()
        if row is None:
            raise ValueError("Lifecycle authority denied")
        return row

    # SQLite's deferred BEGIN must not leave the savepoint as the outermost
    # transaction. Caller must explicitly begin a real write transaction.
    driver = connection.connection.driver_connection
    if not driver.in_transaction:
        raise RuntimeError("Explicit SQLite transaction required")

    with connection.begin_nested():
        record = one("""SELECT request_digest, approver_id FROM lab_identity_approvals
                        WHERE request_id=:id AND consumed=0""", id=request.request_id)
        approval = Approval(record["approver_id"], record["request_digest"])

        def actor(actor_id):
            row = one("""SELECT u.id,u.organization_id,u.active,u.role,o.org_type,
                                a.authority_ref,a.active AS authorized
                         FROM users u JOIN organizations o ON o.id=u.organization_id
                         JOIN lab_identity_authorities a ON a.user_id=u.id
                         AND a.organization_id=u.organization_id
                         WHERE u.id=:id""", id=actor_id)
            return AuthoritySnapshot(row["id"], row["organization_id"], row["active"] == 1,
                row["role"], "FOREST" if row["org_type"] == "FOREST_DEPARTMENT" else "COMMERCIAL",
                row["authorized"] == 1, row["authority_ref"])

        row = one("""SELECT u.id,u.organization_id,u.active,u.role,o.org_type,v.version
                     FROM users u JOIN organizations o ON o.id=u.organization_id
                     JOIN lab_identity_versions v ON v.user_id=u.id
                     WHERE u.id=:id""", id=request.target_id)
        target = TargetSnapshot(row["id"], row["organization_id"],
            "FOREST" if row["org_type"] == "FOREST_DEPARTMENT" else "COMMERCIAL",
            row["role"], row["active"] == 1, row["version"])
        plan = validate(request, approval, actor(request.initiator_id),
                        actor(approval.approver_id), target, now=now)

        def update(sql, **params):
            if connection.execute(text(sql), params).rowcount != 1:
                raise ValueError("Lifecycle transition conflict")

        update("""UPDATE lab_identity_versions SET version=:next
                  WHERE user_id=:id AND version=:old""",
               next=plan["next_version"], id=target.actor_id, old=target.version)
        update("""UPDATE users SET active=:active WHERE id=:id AND active=:old
                  AND organization_id=:org AND role=:role""",
               active=plan["active"], id=target.actor_id, old=target.active,
               org=target.organization_id, role=target.role)
        update("""UPDATE lab_identity_approvals SET consumed=1
                  WHERE request_id=:id AND consumed=0 AND request_digest=:digest""",
               id=request.request_id, digest=plan["request_digest"])
        update("""INSERT INTO lab_identity_receipts
                  (request_id,request_digest,target_id,initiator_id,approver_id,version)
                  VALUES (:id,:digest,:target,:initiator,:approver,:version)""",
               id=request.request_id, digest=plan["request_digest"], target=target.actor_id,
               initiator=request.initiator_id, approver=approval.approver_id,
               version=plan["next_version"])
        return {**plan, "lab_mutation_recorded": True, "production_authorized": False}
