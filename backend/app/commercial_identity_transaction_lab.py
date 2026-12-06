"""Disposable SQLite transaction contract, not a production execution adapter.

Uses canonical users and organizations plus lab-only authority, version and
approval tables. Never install these tables or call this from an API.
"""
from sqlalchemy import text
from .commercial_identity_lifecycle import (
    Approval, AuthoritySnapshot, TargetSnapshot, validate,
)


def _actor(one, actor_id):
    row = one("""SELECT u.id,u.organization_id,u.active,u.role,o.org_type,
                        a.authority_ref,a.active AS authorized
                 FROM users u JOIN organizations o ON o.id=u.organization_id
                 JOIN lab_identity_authorities a ON a.user_id=u.id
                 AND a.organization_id=u.organization_id
                 WHERE u.id=:id""", id=actor_id)
    return AuthoritySnapshot(row["id"], row["organization_id"], row["active"] == 1,
        row["role"], "FOREST" if row["org_type"] == "FOREST_DEPARTMENT" else "COMMERCIAL",
        row["authorized"] == 1, row["authority_ref"])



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


        row = one("""SELECT u.id,u.organization_id,u.active,u.role,o.org_type,v.version
                     FROM users u JOIN organizations o ON o.id=u.organization_id
                     JOIN lab_identity_versions v ON v.user_id=u.id
                     WHERE u.id=:id""", id=request.target_id)
        target = TargetSnapshot(row["id"], row["organization_id"],
            "FOREST" if row["org_type"] == "FOREST_DEPARTMENT" else "COMMERCIAL",
            row["role"], row["active"] == 1, row["version"])
        plan = validate(request, approval, _actor(one, request.initiator_id),
                        _actor(one, approval.approver_id), target, now=now)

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


def execute_lab_enrollment(connection, invitation, *, now):
    """Create inactive synthetic identity, epoch, binding and receipt atomically.

    The verified binding and approval are persisted by a trusted fixture setup,
    not by the caller. No real identity proofing, signing or public route.
    """
    from .commercial_identity_invitation import EnrollmentSnapshot, validate as validate_invitation
    from datetime import datetime, timezone
    if (connection.dialect.name != "sqlite"
            or connection.engine.url.database != ":memory:"
            or not connection.in_transaction()
            or not connection.connection.driver_connection.in_transaction):
        raise RuntimeError("Disposable in-memory transaction required")

    def one(sql, **params):
        row = connection.execute(text(sql), params).mappings().one_or_none()
        if row is None:
            raise ValueError("Invitation authority denied")
        return row

    def write(sql, **params):
        if connection.execute(text(sql),params).rowcount != 1:
            raise ValueError("Enrollment transaction conflict")

    with connection.begin_nested():
        record = one("""SELECT digest,approver_id,consumed FROM lab_identity_invitations
                        WHERE invitation_id=:id""", id=invitation.invitation_id)
        proof = one("""SELECT target_id,binding,verified FROM lab_identity_proofs
                       WHERE invitation_id=:id""", id=invitation.invitation_id)
        organization = one("""SELECT o.id,o.org_type,s.active
                              FROM organizations o JOIN lab_identity_org_status s ON s.org=o.id
                              WHERE o.id=:org""", org=invitation.organization_id)
        duplicate = one("""SELECT
            EXISTS(SELECT 1 FROM users WHERE id=:id) AS user_exists,
            EXISTS(SELECT 1 FROM lab_identity_bindings WHERE binding=:binding) AS binding_exists""",
            id=invitation.target_id,binding=invitation.identity_binding)
        approval = Approval(record["approver_id"],record["digest"])
        snapshot = EnrollmentSnapshot(proof["target_id"],proof["binding"],
            proof["verified"] == 1,duplicate["user_exists"] == 1,
            duplicate["binding_exists"] == 1,record["consumed"] != 0,
            organization["id"],organization["active"] == 1,
            "FOREST" if organization["org_type"] == "FOREST_DEPARTMENT" else "COMMERCIAL")
        plan = validate_invitation(invitation,approval,
            _actor(one,invitation.initiator_id),_actor(one,approval.approver_id),snapshot,now=now)
        # Respect canonical column limits; never put personal proof data in the
        # user name or receipt. A production verified display name is pending.
        if len(plan["target_id"]) > 40 or len(plan["organization_id"]) > 40:
            raise ValueError("Invitation authority denied")
        write("""INSERT INTO users(id,organization_id,name,role,active,created_at)
                 VALUES(:id,:org,'Synthetic inactive stakeholder',:role,0,:created)""",
              id=plan["target_id"],org=plan["organization_id"],role=plan["role"],
              created=datetime.fromtimestamp(now,timezone.utc).isoformat())
        write("INSERT INTO lab_identity_versions(user_id,version) VALUES(:id,0)",
              id=plan["target_id"])
        write("INSERT INTO lab_identity_bindings(binding,user_id) VALUES(:binding,:id)",
              binding=proof["binding"],id=plan["target_id"])
        write("""UPDATE lab_identity_invitations SET consumed=1
                 WHERE invitation_id=:id AND consumed=0 AND digest=:digest""",
              id=invitation.invitation_id,digest=plan["invitation_digest"])
        write("""INSERT INTO lab_identity_enrollment_receipts(invitation_id,digest,target_id,approver_id)
                 VALUES(:id,:digest,:target,:approver)""",
              id=invitation.invitation_id,digest=plan["invitation_digest"],
              target=plan["target_id"],approver=approval.approver_id)
        return {**plan,"lab_enrollment_recorded":True,"production_authorized":False}
