"""In-memory transaction acceptance only; canonical grant table is reused."""
from sqlalchemy import text
from .commercial_review_grant_lifecycle import Actor,Task,Reviewer,Grant,Approval,Action,validate,digest

def execute(connection,request,*,now):
    if (connection.dialect.name!="sqlite" or connection.engine.url.database!=":memory:"
        or not connection.in_transaction() or not connection.connection.driver_connection.in_transaction):
        raise RuntimeError("Disposable explicit transaction required")
    def one(sql,**params):
        row=connection.execute(text(sql),params).mappings().one_or_none()
        if row is None:raise ValueError("Grant request unavailable")
        return row
    def write(sql,**params):
        if connection.execute(text(sql),params).rowcount!=1:raise ValueError("Grant transaction conflict")
    def actor(uid):
        r=one("""SELECT u.id,u.organization_id,u.role,u.active,o.org_type,a.task_id,a.action,a.authority_ref,a.active AS authorized
            FROM users u JOIN organizations o ON o.id=u.organization_id JOIN lab_review_grant_authorities a
            ON a.user_id=u.id AND a.organization_id=u.organization_id
            WHERE u.id=:id AND a.task_id=:task AND a.action=:action AND a.authority_ref=:ref
            AND a.valid_from<=:now AND a.valid_until>:now""",
            id=uid,task=request.task_id,action=request.action.value,ref=request.authority_ref,now=now)
        return Actor(r["id"],r["organization_id"],r["role"],r["org_type"],r["active"]==1,r["task_id"],Action(r["action"]),r["authority_ref"],r["authorized"]==1)
    with connection.begin_nested():
        a=one("SELECT digest,approver_id FROM lab_review_grant_approvals WHERE request_id=:id AND consumed=0",id=request.request_id)
        approval=Approval(a["approver_id"],a["digest"])
        t=one("""SELECT t.id,s.owner_id,s.organization_id,o.org_type,j.stakeholder_id
            FROM work_tasks t JOIN journeys j ON j.id=t.journey_id JOIN commercial_journey_scope s ON s.journey_id=j.id
            JOIN organizations o ON o.id=s.organization_id WHERE t.id=:id""",id=request.task_id)
        task=Task(t["id"],t["owner_id"],t["organization_id"],t["org_type"],t["owner_id"]==t["stakeholder_id"])
        u=one("""SELECT u.id,u.organization_id,u.role,u.active,o.org_type FROM users u
            JOIN organizations o ON o.id=u.organization_id WHERE u.id=:id""",id=request.reviewer_id)
        reviewer=Reviewer(u["id"],u["organization_id"],u["role"],u["org_type"],u["active"]==1)
        params={"task":request.task_id,"reviewer":request.reviewer_id}
        row=connection.execute(text("SELECT * FROM commercial_task_review_grants WHERE task_id=:task AND reviewer_id=:reviewer"),params).mappings().one_or_none()
        version=connection.execute(text("SELECT version FROM lab_review_grant_versions WHERE task_id=:task AND reviewer_id=:reviewer"),params).scalar_one_or_none()
        if (row is None)!=(version is None):raise ValueError("Grant version missing or orphaned")
        grant=Grant(request.task_id,request.reviewer_id,row["reviewer_org_id"] if row else request.reviewer_org,
                    row["active"]==1 if row else False,row["authority_ref"] if row else "",version if row else 0,row is not None)
        plan=validate(request,approval,actor(request.initiator_id),actor(approval.approver_id),task,reviewer,grant,now=now)
        if row is None:
            write("INSERT INTO commercial_task_review_grants VALUES (:task,:reviewer,:org,:active,:ref)",
                  **params,org=request.reviewer_org,active=plan["active"],ref=plan["authority_ref"])
            write("INSERT INTO lab_review_grant_versions VALUES (:task,:reviewer,:v)",**params,v=plan["next_version"])
        else:
            write("""UPDATE commercial_task_review_grants SET active=:active,authority_ref=:ref WHERE task_id=:task AND reviewer_id=:reviewer
                AND reviewer_org_id=:org AND active=:old AND authority_ref=:old_ref""",
                **params,active=plan["active"],ref=plan["authority_ref"],org=grant.reviewer_org,old=grant.active,old_ref=grant.authority_ref)
            write("UPDATE lab_review_grant_versions SET version=:v WHERE task_id=:task AND reviewer_id=:reviewer AND version=:old",
                  **params,v=plan["next_version"],old=grant.version)
        after=Grant(grant.task_id,grant.reviewer_id,grant.reviewer_org,plan["active"],plan["authority_ref"],plan["next_version"],True)
        write("UPDATE lab_review_grant_approvals SET consumed=1 WHERE request_id=:id AND consumed=0 AND digest=:d",id=request.request_id,d=plan["request_digest"])
        write("""INSERT INTO lab_review_grant_receipts VALUES (:id,:d,:before,:after,:v,:actor,:approver)""",
              id=request.request_id,d=plan["request_digest"],before=plan["before_digest"],after=after.digest(),
              v=plan["next_version"],actor=request.initiator_id,approver=approval.approver_id)
        return {**plan,"after_digest":after.digest(),"lab_mutation_recorded":True}
