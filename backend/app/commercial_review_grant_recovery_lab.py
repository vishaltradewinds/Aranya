"""Prepare a populated disposable recovery source from executed grant decisions.

No production source, no exported credentials, no fabricated legacy history.
The shell harness owns backup, restoration and source/target cleanup.
"""
from datetime import datetime,timezone
from pathlib import Path
import sqlalchemy as sa
from sqlalchemy import text,create_engine
from sqlalchemy.pool import NullPool
from alembic import command
from alembic.config import Config
from .commercial_review_grant_native_lab import DATABASE,AUTH,REQUEST,RECEIPT,VERSION,TASK,R,BORG
from .commercial_review_grant_persistence_candidate import candidate_metadata,candidate_tables,PREFIX,IMMUTABLE
from .commercial_review_grant_lifecycle import Grant,GrantRequest,Action
from .db_security_probe import identity,require,scalar

SOURCE="aranya_grant_recovery_source"
TARGET="aranya_grant_recovery_target"
COPY=("organizations","users","journeys","commercial_journey_scope","work_tasks","evidence_objects",
      "commercial_task_evidence","work_outcomes","commercial_outcome_manifests","commercial_task_review_grants","commercial_outcome_reviews")

def prepare(admin):
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test","Disposable lab required")
    with engine.connect() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM pg_database WHERE datname IN (:s,:t)",{"s":SOURCE,"t":TARGET})==0,"Recovery database exists")
    with admin.connect() as c:
        require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,"aranya_lab","aranya_lab"),"Wrong fixture")
        records={}
        metadata=sa.MetaData()
        for name in COPY:
            table=sa.Table(name,metadata,autoload_with=c,schema="public")
            records[name]=[dict(row) for row in c.execute(sa.select(table)).mappings()]
        grants=records["commercial_task_review_grants"]
        history=records["commercial_outcome_reviews"]
        require(len(grants)==1 and len(history)==1,"Unexpected grant recovery population")
        decisions=c.execute(text(f"""SELECT q.payload,q.digest,q.approver,q.approval_digest,q.created_at,q.approved_at,
             x.before_digest,x.after_digest,x.version,x.executed_at
             FROM {REQUEST} q JOIN {RECEIPT} x ON x.id=q.id ORDER BY x.version""")).mappings().all()
        authorities=c.execute(text(f"SELECT * FROM {AUTH} ORDER BY actor,action")).mappings().all()
        current=scalar(c,f"SELECT version FROM {VERSION} WHERE task=:t AND reviewer=:r",{"t":TASK,"r":R})
        require(len(decisions)==current==6,"Incomplete executed decision chain")
    created=False
    dest=None
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
            identity(c);c.exec_driver_sql(f"CREATE DATABASE {SOURCE} TEMPLATE template0")
        created=True
        dest=create_engine(engine.url.set(database=SOURCE),poolclass=NullPool,hide_parameters=True)
        with dest.begin() as c:
            require(scalar(c,"SELECT current_database()")==SOURCE,"Wrong recovery source")
            c.exec_driver_sql(f"REVOKE ALL ON DATABASE {SOURCE} FROM PUBLIC")
            c.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
            config=Config()
            config.set_main_option("script_location",str(Path(__file__).resolve().parents[1]/"alembic"))
            config.attributes["connection"]=c
            command.upgrade(config,"0030_commercial_review_grants")
            target_metadata=sa.MetaData()
            for name in COPY:
                table=sa.Table(name,target_metadata,autoload_with=c,schema="public")
                if records[name]:c.execute(table.insert(),records[name])
            m=candidate_metadata();tables=candidate_tables(m)
            require(scalar(c,"SELECT version_num FROM public.alembic_version")=="0030_commercial_review_grants","Recovery revision mismatch")
            require(all(scalar(c,"SELECT count(*) FROM public."+t.name)==0 for t in tables),"Unexpected migration bootstrap")
            def insert(name,values):c.execute(m.tables[PREFIX+name].insert(),values)
            for i,row in enumerate(authorities):
                insert("authorities",dict(id="recovery-authority-"+str(i),actor_id=row["actor"],organization_id=row["org"],
                    task_id=row["task"],action=row["action"],authority_ref=row["ref"],valid_from=row["valid_from"],
                    valid_until=row["valid_until"],active=row["active"]))
            before=Grant(TASK,R,BORG,False,"",0,False)
            for row in decisions:
                p=row["payload"]
                req=GrantRequest(**{k:v for k,v in p.items() if k!="schema"})
                # Action is a str-valued Enum; reconstruct typed policy object.
                req=GrantRequest(req.request_id,req.task_id,req.task_org,req.reviewer_id,req.reviewer_org,req.initiator_id,
                    Action(req.action),req.expected_version,req.expected_grant_digest,req.authority_ref,req.expires_at)
                after=Grant(TASK,R,BORG,req.action==Action.ISSUE,req.authority_ref if req.action==Action.ISSUE else before.authority_ref,row["version"],True)
                require(req.digest()==row["digest"]==row["approval_digest"] and before.digest()==req.expected_grant_digest==row["before_digest"]
                    and after.digest()==row["after_digest"] and after.version==before.version+1,"Recovery chain mismatch")
                insert("requests",dict(id=req.request_id,task_id=req.task_id,task_org=req.task_org,reviewer_id=req.reviewer_id,reviewer_org=req.reviewer_org,
                    initiator_id=req.initiator_id,action=req.action.value,expected_version=req.expected_version,expected_grant_digest=req.expected_grant_digest,
                    authority_ref=req.authority_ref,created_at=row["created_at"],expires_at=datetime.fromtimestamp(req.expires_at,timezone.utc),request_digest=req.digest()))
                insert("approvals",dict(request_id=req.request_id,request_digest=row["approval_digest"],reviewer_org=req.reviewer_org,
                    initiator_id=req.initiator_id,reviewer_id=req.reviewer_id,approver_id=row["approver"],approved_at=row["approved_at"]))
                insert("receipts",dict(request_id=req.request_id,request_digest=req.digest(),task_id=req.task_id,reviewer_id=req.reviewer_id,
                    before_version=before.version,before_digest=before.digest(),after_version=after.version,after_digest=after.digest(),executed_at=row["executed_at"]))
                before=after
            g=grants[0]
            require((g["task_id"],g["reviewer_id"],g["reviewer_org_id"],g["active"],g["authority_ref"])==(before.task_id,before.reviewer_id,before.reviewer_org,before.active,before.authority_ref),"Current grant does not match executed history")
            insert("versions",dict(task_id=TASK,reviewer_id=R,version=before.version,grant_digest=before.digest(),last_request_id=req.request_id))
            require(scalar(c,"SELECT count(*) FROM public."+PREFIX+"receipts")==6,"Recovery source incomplete")
            # A populated 0030 database must migrate without rewriting history.
            def history_snapshot():
                return {name:scalar(c,f"SELECT encode(sha256(convert_to(coalesce(string_agg(to_jsonb(t)::text,chr(10) ORDER BY to_jsonb(t)::text COLLATE \"C\"),''),'UTF8')),'hex') FROM public.{name} t")
                        for name in (*COPY,*(t.name for t in tables))}
            before_upgrade=history_snapshot()
            command.upgrade(config,"head")
            command.upgrade(config,"head")
            require(scalar(c,"SELECT version_num FROM public.alembic_version")=="0033_forest_identity_consent","Recovery head mismatch")
            require(history_snapshot()==before_upgrade,"Migration rewrote historical data")
            require(scalar(c,"SELECT count(*) FROM public.commercial_review_grant_documentary_links")==0,"Unexpected legacy backfill")
        return {"executed_decisions":6,"documentary_receipts":len(history),"current_grant_active":before.active,"current_grant_version":before.version}
    except Exception:
        if dest is not None:dest.dispose()
        if created:
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
                identity(c);c.exec_driver_sql(f"DROP DATABASE {SOURCE}")
        raise
    finally:
        if dest is not None:dest.dispose()


# A separate source contains genuinely committed canonical history. Keeping it
# separate avoids collisions with the legacy reconstructed decision identifiers.
LINK_SOURCE="aranya_link_recovery_source"
LINK_TARGET="aranya_link_recovery_target"
LINK_TABLE="commercial_review_grant_documentary_links"
LINK_COPY=(*COPY,*(PREFIX+n for n in ("authorities","requests","approvals","receipts","versions")),LINK_TABLE)

def prepare_canonical_link(admin):
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test","Disposable lab required")
    with engine.connect() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM pg_database WHERE datname IN (:s,:t)",{"s":LINK_SOURCE,"t":LINK_TARGET})==0,"Link recovery database exists")
    with admin.begin() as c:
        c.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,"aranya_lab","aranya_lab"),"Wrong fixture")
        metadata=sa.MetaData()
        records={}
        for name in LINK_COPY:
            table=sa.Table(name,metadata,autoload_with=c,schema="public")
            records[name]=[dict(row) for row in c.execute(sa.select(table)).mappings()]
        links=records[LINK_TABLE]
        require(len(links)==1 and links[0]["grant_version"]==5 and links[0]["grant_action"]=="ISSUE","Committed historical link required")
        require(len(records[PREFIX+"receipts"])==6,"Exact canonical execution chain required")
        require(len(records["commercial_outcome_reviews"])==2,"Legacy and canonical documentary records required")
        require(len(records[PREFIX+"versions"])==1 and records[PREFIX+"versions"][0]["version"]==6,"Current revoked version required")
        require(all(not g["active"] for g in records["commercial_task_review_grants"]),"Expected revoked grant fixtures")
    created=False
    dest=None
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
            identity(c)
            c.exec_driver_sql(f"CREATE DATABASE {LINK_SOURCE} TEMPLATE template0")
        created=True
        dest=create_engine(engine.url.set(database=LINK_SOURCE),poolclass=NullPool,hide_parameters=True)
        with dest.begin() as c:
            require(scalar(c,"SELECT current_database()")==LINK_SOURCE,"Wrong link recovery source")
            c.exec_driver_sql(f"REVOKE ALL ON DATABASE {LINK_SOURCE} FROM PUBLIC")
            c.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
            config=Config()
            config.set_main_option("script_location",str(Path(__file__).resolve().parents[1]/"alembic"))
            config.attributes["connection"]=c
            command.upgrade(config,"head")
            require(scalar(c,"SELECT version_num FROM public.alembic_version")=="0033_forest_identity_consent","Link recovery revision mismatch")
            metadata=sa.MetaData()
            for name in LINK_COPY:
                table=sa.Table(name,metadata,autoload_with=c,schema="public")
                require(scalar(c,"SELECT count(*) FROM public."+name)==0,"Unexpected fixture bootstrap")
                if records[name]:
                    c.execute(table.insert(),records[name])
                restored=[dict(row) for row in c.execute(sa.select(table)).mappings()]
                # Compare exact values independently of database row order.
                require(sorted(restored,key=repr)==sorted(records[name],key=repr),"Canonical source copy mismatch")
        return {"canonical_link_records":len(links),"executed_decisions":6,"legacy_unlinked_reviews":1,"historical_grant_version":5,"current_grant_version":6}
    except Exception:
        if dest is not None:dest.dispose()
        if created:
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
                identity(c)
                c.exec_driver_sql(f"DROP DATABASE {LINK_SOURCE}")
        raise
    finally:
        if dest is not None:dest.dispose()
