"""Unmounted authenticated cross-organization grant administration proof.

Restricted service forwards verified Ed25519 claims, never caller actor IDs.
Only one canonical synthetic task. No production issuer or grant bootstrap.
"""
import time
from uuid import uuid4
from typing import Literal
from secrets import token_hex
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import APIRouter,Depends,HTTPException,FastAPI
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import create_engine,text
from sqlalchemy.pool import NullPool
from sqlalchemy.exc import DBAPIError,SQLAlchemyError
from .commercial_identity_token import verify,verification_keys,ISSUER,AUDIENCE
from .department_token import KEY_ID
from .commercial_review_grant_canonical_execution_lab import AUTH,REQ,APP,REC,VER,FN,FN_SIGNATURE,NEW,FIRST
from .commercial_review_grant_native_lab import DATABASE,SCHEMA,OWNER,EXEC,ORG,A,BORG,B,R,T,J,REF,HASH
from .db_security_probe import require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role

ROLE="aranya_grant_admin_http"
CREATE=SCHEMA+".create_grant_request"
APPROVE=SCHEMA+".approve_grant_request"
ACTOR=SCHEMA+".assert_grant_actor"
SNAPSHOT=SCHEMA+".grant_admin_snapshot"
EXECUTE=SCHEMA+".execute_authenticated_grant"
LIST=SCHEMA+".list_governed_grants"
CAPABILITIES=SCHEMA+".grant_dashboard_capabilities"
HISTORY=SCHEMA+".grant_documentary_history"
LINK="public.commercial_review_grant_documentary_links"
bearer=HTTPBearer(auto_error=False)

class RequestBody(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    task_id:str=Field(min_length=1,max_length=40)
    reviewer_id:str=Field(min_length=1,max_length=40)
    action:Literal["ISSUE","REVOKE"]
    authority_ref:str=Field(min_length=1,max_length=500)
    expected_version:int|None=Field(default=None,ge=0,lt=2147483647)
    expected_grant_digest:str|None=Field(default=None,pattern="^[0-9a-f]{64}$")

class ApprovalBody(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    request_digest:str=Field(pattern="^[0-9a-f]{64}$")

def install(c,password):
    require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,"aranya_lab","aranya_lab"),"Wrong fixture")
    c.exec_driver_sql(f"CREATE ROLE {ROLE} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
    c.exec_driver_sql(f"GRANT CONNECT ON DATABASE {DATABASE} TO {ROLE}")
    c.exec_driver_sql(f"GRANT USAGE ON SCHEMA {SCHEMA} TO {ROLE}")
    c.execute(text("INSERT INTO public.commercial_identity_epochs VALUES (:id,2)"),{"id":B})
    c.exec_driver_sql(f"GRANT SELECT,UPDATE(epoch) ON public.commercial_identity_epochs TO {OWNER}")
    c.exec_driver_sql(f"GRANT INSERT ON {REQ},{APP} TO {OWNER}")
    # The restricted login gets no direct table access. The existing bounded
    # definer receives only SELECT on historical documentary records.
    c.exec_driver_sql(f"GRANT SELECT ON public.commercial_outcome_reviews,{LINK} TO {OWNER}")
    c.exec_driver_sql(f"""CREATE FUNCTION {ACTOR}(p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_task text,p_action text,p_ref text)
       RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog AS $actor$
       BEGIN
         IF session_user NOT IN ('{ROLE}','{EXEC}') OR p_task NOT IN ('{NEW}','{FIRST}') OR p_exp<=extract(epoch FROM clock_timestamp()) OR p_action NOT IN ('ISSUE','REVOKE')
           OR p_ref<>'{REF}' OR NOT ((p_actor='{A}' AND p_org='{ORG}') OR (p_actor='{B}' AND p_org='{BORG}'))
           THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         PERFORM u.id FROM public.users u JOIN public.organizations o ON o.id=u.organization_id
           JOIN public.commercial_identity_epochs e ON e.user_id=u.id
           JOIN {AUTH} g ON g.actor_id=u.id AND g.organization_id=o.id
           WHERE u.id=p_actor AND o.id=p_org AND u.active AND u.role='ADMIN' AND o.org_type='COMMERCIAL'
             AND e.epoch=p_epoch AND g.active AND g.task_id=p_task AND g.action=p_action AND g.authority_ref=p_ref
             AND g.valid_from<=clock_timestamp() AND g.valid_until>clock_timestamp() FOR SHARE OF u,o,e,g;
         IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
       END $actor$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {SNAPSHOT}(p_task text,p_action text)
       RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog AS $snapshot$
       DECLARE g record; v record; present boolean; versioned boolean; state jsonb; version_number bigint; digest_value text;
       BEGIN
         PERFORM t.id FROM public.work_tasks t JOIN public.journeys j ON j.id=t.journey_id
           JOIN public.commercial_journey_scope s ON s.journey_id=j.id
           WHERE t.id=p_task AND s.owner_id='{T}' AND j.stakeholder_id=s.owner_id AND s.organization_id='{ORG}' FOR UPDATE OF t;
         IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         IF p_action='ISSUE' AND NOT EXISTS(SELECT 1 FROM public.users u JOIN public.organizations o ON o.id=u.organization_id
             WHERE u.id='{R}' AND u.active AND u.role='COMPLIANCE' AND o.id='{BORG}' AND o.org_type='COMMERCIAL')
           THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         SELECT * INTO g FROM public.commercial_task_review_grants WHERE task_id=p_task AND reviewer_id='{R}' FOR SHARE;
         present:=FOUND;
         SELECT * INTO v FROM {VER} WHERE task_id=p_task AND reviewer_id='{R}' FOR SHARE;
         versioned:=FOUND;
         IF present<>versioned OR (present AND (g.reviewer_org_id<>'{BORG}' OR g.active=(p_action='ISSUE')))
            OR (NOT present AND p_action<>'ISSUE') OR (present AND v.version>=2147483647)
           THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         version_number:=CASE WHEN present THEN v.version ELSE 0 END;
         state:=jsonb_build_object('schema','aranya.review-grant.snapshot.v1','task_id',p_task,'reviewer_id','{R}',
           'reviewer_org','{BORG}','active',CASE WHEN present THEN g.active ELSE false END,
           'authority_ref',CASE WHEN present THEN g.authority_ref ELSE '' END,'version',version_number,'exists',present);
         digest_value:={HASH}(state);
         IF present AND v.grant_digest<>digest_value THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         RETURN jsonb_build_object('version',version_number,'digest',digest_value);
       END $snapshot$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {CREATE}(p_id text,p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_task text,p_reviewer text,p_action text,p_ref text,p_expected bigint,p_digest text)
       RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $create$
       DECLARE d text; expiry bigint; snapshot jsonb;
       BEGIN
         IF p_actor<>'{A}' OR p_org<>'{ORG}' OR p_task NOT IN ('{NEW}','{FIRST}') OR p_reviewer<>'{R}'
           OR p_id !~ '^[0-9a-f]{{32}}$' THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         PERFORM {ACTOR}(p_actor,p_org,p_epoch,p_exp,p_task,p_action,p_ref);
         snapshot:={SNAPSHOT}(p_task,p_action);
         IF (p_expected IS NULL)<>(p_digest IS NULL) OR
           (p_expected IS NOT NULL AND ((snapshot->>'version')::bigint<>p_expected OR snapshot->>'digest'<>p_digest))
           THEN RAISE EXCEPTION 'Stale grant snapshot' USING ERRCODE='42501'; END IF;
         IF p_exp<=extract(epoch FROM clock_timestamp()) THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         expiry:=floor(extract(epoch FROM clock_timestamp()))::bigint+300;
         d:={HASH}(jsonb_build_object('schema','aranya.review-grant.lifecycle.v1','request_id',p_id,'task_id',p_task,
           'task_org',p_org,'reviewer_id',p_reviewer,'reviewer_org','{BORG}','initiator_id',p_actor,'action',p_action,
           'expected_version',(snapshot->>'version')::bigint,'expected_grant_digest',snapshot->>'digest','authority_ref',p_ref,'expires_at',expiry));
         INSERT INTO {REQ}(id,task_id,task_org,reviewer_id,reviewer_org,initiator_id,action,expected_version,expected_grant_digest,authority_ref,created_at,expires_at,request_digest)
           VALUES(p_id,p_task,p_org,p_reviewer,'{BORG}',p_actor,p_action,(snapshot->>'version')::bigint,snapshot->>'digest',p_ref,clock_timestamp(),to_timestamp(expiry),d);
         RETURN d;
       END $create$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {APPROVE}(p_id text,p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_digest text)
       RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $approve$
       DECLARE q record; snapshot jsonb;
       BEGIN
         IF p_actor<>'{B}' OR p_org<>'{BORG}' THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         PERFORM pg_advisory_xact_lock(hashtextextended(p_id,9));
         SELECT * INTO q FROM {REQ} WHERE id=p_id AND task_id IN ('{NEW}','{FIRST}') AND reviewer_id='{R}' AND reviewer_org=p_org;
         IF NOT FOUND OR q.initiator_id<>'{A}' OR q.request_digest<>p_digest OR q.expires_at<=clock_timestamp()
           OR EXISTS(SELECT 1 FROM {APP} WHERE request_id=p_id) THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         PERFORM {ACTOR}(p_actor,p_org,p_epoch,p_exp,q.task_id,q.action,q.authority_ref);
         snapshot:={SNAPSHOT}(q.task_id,q.action);
         IF (snapshot->>'version')::bigint<>q.expected_version OR snapshot->>'digest'<>q.expected_grant_digest
            OR p_exp<=extract(epoch FROM clock_timestamp())
           THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
         INSERT INTO {APP}(request_id,request_digest,reviewer_org,initiator_id,reviewer_id,approver_id,approved_at)
           VALUES(p_id,p_digest,p_org,q.initiator_id,q.reviewer_id,p_actor,clock_timestamp());
         RETURN true;
       END $approve$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {EXECUTE}(p_id text,p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_digest text)
        RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $execute$
        DECLARE q record;
        BEGIN
          IF session_user<>'{EXEC}' OR p_actor<>'{A}' OR p_org<>'{ORG}' THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
          SELECT * INTO q FROM {REQ} WHERE id=p_id AND initiator_id=p_actor AND task_org=p_org
            AND task_id IN ('{NEW}','{FIRST}') AND reviewer_id='{R}' AND request_digest=p_digest;
          IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
          PERFORM {ACTOR}(p_actor,p_org,p_epoch,p_exp,q.task_id,q.action,q.authority_ref);
          RETURN {FN}(p_id,p_actor,p_epoch,p_exp);
        END $execute$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {LIST}(p_actor text,p_org text,p_epoch bigint,p_exp bigint)
        RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $list$
        DECLARE result jsonb;
        BEGIN
          IF session_user<>'{ROLE}' OR p_exp<=extract(epoch FROM clock_timestamp())
            OR NOT ((p_actor='{A}' AND p_org='{ORG}') OR (p_actor='{B}' AND p_org='{BORG}'))
            THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
          PERFORM u.id FROM public.users u JOIN public.organizations o ON o.id=u.organization_id
            JOIN public.commercial_identity_epochs e ON e.user_id=u.id
            WHERE u.id=p_actor AND u.organization_id=p_org AND u.active AND u.role='ADMIN'
              AND o.org_type='COMMERCIAL' AND e.epoch=p_epoch FOR SHARE OF u,o,e;
          IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
          SELECT coalesce(jsonb_agg(to_jsonb(z) ORDER BY z.created_at DESC,z.id),'[]'::jsonb) INTO result FROM (
            SELECT q.id,q.task_id,q.reviewer_id,q.action,q.authority_ref,q.expected_version,
              q.expected_grant_digest,q.request_digest,q.created_at,q.expires_at,
              CASE WHEN r.request_id IS NOT NULL THEN 'EXECUTED'
                   WHEN q.expires_at<=clock_timestamp() THEN 'EXPIRED'
                   WHEN a.request_id IS NOT NULL THEN 'APPROVED' ELSE 'PENDING' END AS state,
              CASE WHEN r.request_id IS NOT NULL THEN jsonb_build_object(
                'request_id',r.request_id,'request_digest',r.request_digest,
                'before_version',r.before_version,'before_digest',r.before_digest,
                'after_version',r.after_version,'after_digest',r.after_digest,'executed_at',r.executed_at)
                ELSE NULL END AS receipt
            FROM {REQ} q LEFT JOIN {APP} a ON a.request_id=q.id AND a.request_digest=q.request_digest
              LEFT JOIN {REC} r ON r.request_id=q.id AND r.request_digest=q.request_digest
            WHERE q.task_id IN ('{NEW}','{FIRST}') AND q.reviewer_id='{R}'
              AND q.task_org='{ORG}' AND q.reviewer_org='{BORG}'
              AND (q.task_org=p_org OR q.reviewer_org=p_org)
              AND EXISTS (SELECT 1 FROM {AUTH} g WHERE g.actor_id=p_actor AND g.organization_id=p_org
                AND g.task_id=q.task_id AND g.action=q.action AND g.authority_ref=q.authority_ref
                AND g.active AND g.valid_from<=clock_timestamp() AND g.valid_until>clock_timestamp())
            ORDER BY q.created_at DESC,q.id LIMIT 100
          ) z;
          IF p_exp<=extract(epoch FROM clock_timestamp()) THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
          RETURN jsonb_build_object('access_profile','REVIEW_GRANT_READ_LAB','production_authorized',false,
            'mutation_enabled',false,'session_expires',p_exp,'requests',result);
        END $list$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {CAPABILITIES}(p_actor text,p_org text,p_epoch bigint,p_exp bigint)
        RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $capabilities$
        DECLARE profile jsonb; row_data jsonb; snapshot jsonb; actions jsonb:='[]'::jsonb;
            creation jsonb:='[]'::jsonb; candidate record; permitted boolean;
        BEGIN
          profile:={LIST}(p_actor,p_org,p_epoch,p_exp);
          FOR row_data IN SELECT value FROM jsonb_array_elements(profile->'requests') LOOP
            permitted:=false;
            IF row_data->>'id' ~ '^[0-9a-f]{{32}}$'
              AND ((p_actor='{B}' AND row_data->>'state'='PENDING')
                OR (p_actor='{A}' AND row_data->>'state'='APPROVED')) THEN
              BEGIN
                PERFORM {ACTOR}(p_actor,p_org,p_epoch,p_exp,row_data->>'task_id',row_data->>'action',row_data->>'authority_ref');
                snapshot:={SNAPSHOT}(row_data->>'task_id',row_data->>'action');
                permitted:=(snapshot->>'version')::bigint=(row_data->>'expected_version')::bigint
                  AND snapshot->>'digest'=row_data->>'expected_grant_digest';
                IF p_actor='{A}' AND permitted THEN
                  permitted:=EXISTS(SELECT 1 FROM {AUTH} g JOIN public.users u ON u.id=g.actor_id AND u.organization_id=g.organization_id
                    JOIN public.organizations o ON o.id=g.organization_id JOIN {APP} a ON a.approver_id=u.id
                    WHERE a.request_id=row_data->>'id' AND a.request_digest=row_data->>'request_digest'
                      AND g.actor_id='{B}' AND g.organization_id='{BORG}' AND g.task_id=row_data->>'task_id'
                      AND g.action=row_data->>'action' AND g.authority_ref=row_data->>'authority_ref'
                      AND g.active AND g.valid_from<=clock_timestamp() AND g.valid_until>clock_timestamp()
                      AND u.active AND u.role='ADMIN' AND o.org_type='COMMERCIAL');
                END IF;
              EXCEPTION WHEN insufficient_privilege THEN permitted:=false;
              END;
            END IF;
            actions:=actions||jsonb_build_array(jsonb_build_object('id',row_data->>'id',
              'request_digest',row_data->>'request_digest','can_approve',permitted AND p_actor='{B}',
              'can_execute',permitted AND p_actor='{A}'));
          END LOOP;
          IF p_actor='{A}' THEN
            FOR candidate IN SELECT DISTINCT g.task_id,g.action,g.authority_ref FROM {AUTH} g
              WHERE g.actor_id=p_actor AND g.organization_id=p_org AND g.task_id IN ('{NEW}','{FIRST}')
                AND g.active AND g.valid_from<=clock_timestamp() AND g.valid_until>clock_timestamp()
              ORDER BY g.task_id,g.action,g.authority_ref LIMIT 100 LOOP
              BEGIN
                PERFORM {ACTOR}(p_actor,p_org,p_epoch,p_exp,candidate.task_id,candidate.action,candidate.authority_ref);
                snapshot:={SNAPSHOT}(candidate.task_id,candidate.action);
                creation:=creation||jsonb_build_array(jsonb_build_object('task_id',candidate.task_id,
                  'reviewer_id','{R}','action',candidate.action,'authority_ref',candidate.authority_ref,
                  'expected_version',(snapshot->>'version')::bigint,'expected_grant_digest',snapshot->>'digest'));
              EXCEPTION WHEN insufficient_privilege THEN NULL;
              END;
            END LOOP;
          END IF;
          IF p_exp<=extract(epoch FROM clock_timestamp()) THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
          RETURN jsonb_build_object('access_profile','REVIEW_GRANT_CAPABILITY_LAB','production_authorized',false,
            'mutation_enabled',false,'session_expires',p_exp,'creation_options',creation,'request_actions',actions);
        END $capabilities$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {HISTORY}(p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_task text)
        RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $history$
        DECLARE report jsonb;
        BEGIN
          IF session_user<>'{ROLE}' OR p_task NOT IN ('{NEW}','{FIRST}') OR p_task IS NULL
            THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
          -- Current read entitlement is intentionally distinct from historical
          -- review authority. Require the existing task-scoped ISSUE authority.
          PERFORM {ACTOR}(p_actor,p_org,p_epoch,p_exp,p_task,'ISSUE','{REF}');
          PERFORM t.id FROM public.work_tasks t JOIN public.journeys j ON j.id=t.journey_id
            JOIN public.commercial_journey_scope s ON s.journey_id=j.id
            WHERE t.id=p_task AND s.owner_id='{T}' AND s.organization_id='{ORG}'
              AND j.stakeholder_id=s.owner_id FOR SHARE OF t,j,s;
          IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
          WITH classified AS (
            SELECT d.outcome_id,l.outcome_id AS linked,
              (l.outcome_id IS NOT NULL AND q.id IS NOT NULL AND x.request_id IS NOT NULL
                AND l.task_id=d.task_id AND l.reviewer_id=d.reviewer_id AND l.authority_ref=d.authority_ref
                AND l.grant_action='ISSUE' AND q.reviewer_org=d.reviewer_org_id AND q.task_org='{ORG}'
                AND l.grant_version BETWEEN 1 AND 2147483647 AND length(l.grant_digest)=64) AS exact,
              (l.outcome_id IS NOT NULL AND g.task_id IS NOT NULL AND g.active IS NOT TRUE) AS inactive,
              (l.outcome_id IS NOT NULL AND v.version>l.grant_version) AS superseded
            FROM public.commercial_outcome_reviews d
            LEFT JOIN {LINK} l ON l.outcome_id=d.outcome_id
            LEFT JOIN {REQ} q ON q.id=l.request_id AND q.action=l.grant_action AND q.authority_ref=l.authority_ref
            LEFT JOIN {REC} x ON (x.request_id,x.task_id,x.reviewer_id,x.after_version,x.after_digest)=
              (l.request_id,l.task_id,l.reviewer_id,l.grant_version,l.grant_digest)
            LEFT JOIN {VER} v ON (v.task_id,v.reviewer_id)=(l.task_id,l.reviewer_id)
            LEFT JOIN public.commercial_task_review_grants g ON (g.task_id,g.reviewer_id)=(l.task_id,l.reviewer_id)
            WHERE d.task_id=p_task AND d.reviewer_id='{R}' AND d.reviewer_org_id='{BORG}' AND d.authority_ref='{REF}'
          ) SELECT jsonb_build_object('documentary_receipts',count(*),
            'linked_receipts',count(*) FILTER (WHERE linked IS NOT NULL),
            'unlinked_receipts',count(*) FILTER (WHERE linked IS NULL),
            'exact_structural_bindings',count(*) FILTER (WHERE exact IS TRUE),
            'inconsistent_bindings',count(*) FILTER (WHERE linked IS NOT NULL AND exact IS NOT TRUE),
            'linked_current_grant_inactive',count(*) FILTER (WHERE inactive IS TRUE),
            'linked_newer_current_version',count(*) FILTER (WHERE superseded IS TRUE))
          INTO report FROM classified;
          IF p_exp<=extract(epoch FROM clock_timestamp()) THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
          RETURN report||jsonb_build_object('access_profile','REVIEW_GRANT_HISTORY_LAB',
            'task_id',p_task,'mutation_enabled',false,'historical_authority_verified',false,
            'legacy_backfill_authorized',false,'production_authorized',false);
        END $history$""")
    for fn,sig in ((ACTOR,"text,text,bigint,bigint,text,text,text"),(SNAPSHOT,"text,text"),
                   (CREATE,"text,text,text,bigint,bigint,text,text,text,text,bigint,text"),(APPROVE,"text,text,text,bigint,bigint,text"),
                   (EXECUTE,"text,text,text,bigint,bigint,text"),(LIST,"text,text,bigint,bigint"),(CAPABILITIES,"text,text,bigint,bigint"),(HISTORY,"text,text,bigint,bigint,text")):
        c.exec_driver_sql(f"ALTER FUNCTION {fn}({sig}) OWNER TO {OWNER}")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}({sig}) FROM PUBLIC")
        if fn in (CREATE,APPROVE,LIST,CAPABILITIES,HISTORY):c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {fn}({sig}) TO {ROLE}")
        if fn==EXECUTE:c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {fn}({sig}) TO {EXEC}")
    # Once the actor-bound wrapper exists, even a direct executor login
    # cannot bypass it through the previously qualified primitive.
    c.exec_driver_sql(f"REVOKE EXECUTE ON FUNCTION {FN}({FN_SIGNATURE}) FROM {EXEC}")

def make_router(engine,trust,executor,*,governed_dashboard=False):
    from .db import RUNTIME
    if not(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test" and engine.dialect.name=="postgresql"
           and engine.url.database==DATABASE and engine.url.username==ROLE and executor.dialect.name=="postgresql"
           and executor.url.database==DATABASE and executor.url.username==EXEC):raise RuntimeError("Disposable grant administration only")
    router=APIRouter(prefix="/api/v1/reviewer-grants")
    def claims(credentials:HTTPAuthorizationCredentials=Depends(bearer)):
        if credentials is None:raise HTTPException(401,"Authentication required")
        try:t=verify(credentials.credentials,trust)
        except (ValueError,TypeError,OverflowError,jwt.InvalidTokenError):raise HTTPException(401,"Invalid identity") from None
        if t["role"]!="ADMIN":raise HTTPException(403,"Authority denied")
        return t
    def run(sql,t,params,*,execution=False):
        selected,role=(executor,EXEC) if execution else (engine,ROLE)
        try:
            with selected.begin() as c:
                if tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())!=(DATABASE,role,role):
                    raise HTTPException(503,"Administration unavailable")
                return c.execute(text(sql),{**params,"actor":t["sub"],"org":t["org"],"epoch":t["epoch"],"exp":t["exp"]}).scalar_one()
        except DBAPIError as exc:
            if getattr(exc.orig,"sqlstate",None)=="42501":raise HTTPException(403,"Authority denied") from None
            print("Grant administration SQLSTATE="+str(getattr(exc.orig,"sqlstate",None)),flush=True)
            raise HTTPException(503,"Administration unavailable") from None
        except SQLAlchemyError:raise HTTPException(503,"Administration unavailable") from None
    @router.get("/requests")
    def list_requests(t=Depends(claims)):
        if governed_dashboard is True:
            result=run(f"SELECT {LIST}(:actor,:org,:epoch,:exp)||jsonb_build_object('capability',{CAPABILITIES}(:actor,:org,:epoch,:exp))",t,{})
            return {**result,"access_profile":"REVIEW_GRANT_GOVERNED_LAB","mutation_enabled":True}
        return run(f"SELECT {LIST}(:actor,:org,:epoch,:exp)",t,{})
    @router.get("/capabilities")
    def capabilities(t=Depends(claims)):
        return run(f"SELECT {CAPABILITIES}(:actor,:org,:epoch,:exp)",t,{})
    @router.get("/history/{task_id}")
    def history(task_id:str,t=Depends(claims)):
        if not 1<=len(task_id)<=40:raise HTTPException(403,"Authority denied")
        return run(f"SELECT {HISTORY}(:actor,:org,:epoch,:exp,:task)",t,{"task":task_id})
    @router.post("/requests",status_code=201)
    def create(body:RequestBody,t=Depends(claims)):
        if governed_dashboard is True and (body.expected_version is None or body.expected_grant_digest is None):
            raise HTTPException(403,"Exact grant snapshot required")
        rid=uuid4().hex
        d=run(f"SELECT {CREATE}(:id,:actor,:org,:epoch,:exp,:task,:reviewer,:action,:ref,:version,:digest)",t,
              {"id":rid,"task":body.task_id,"reviewer":body.reviewer_id,"action":body.action,"ref":body.authority_ref,
               "version":body.expected_version,"digest":body.expected_grant_digest})
        return {"id":rid,"request_digest":d,"state":"PENDING","production_authorized":False}
    @router.post("/requests/{rid}/approval",status_code=201)
    def approve(rid:str,body:ApprovalBody,t=Depends(claims)):
        if len(rid)!=32 or any(x not in "0123456789abcdef" for x in rid):raise HTTPException(403,"Authority denied")
        run(f"SELECT {APPROVE}(:id,:actor,:org,:epoch,:exp,:digest)",t,{"id":rid,"digest":body.request_digest})
        return {"id":rid,"state":"APPROVED","production_authorized":False}
    @router.post("/requests/{rid}/execute")
    def execute(rid:str,body:ApprovalBody,t=Depends(claims)):
        if len(rid)!=32 or any(x not in "0123456789abcdef" for x in rid):raise HTTPException(403,"Authority denied")
        v=run(f"SELECT {EXECUTE}(:id,:actor,:org,:epoch,:exp,:digest)",t,{"id":rid,"digest":body.request_digest},execution=True)
        return {"id":rid,"state":"EXECUTED","version":v,"production_authorized":False}
    return router

def qualify(admin,executor):
    from fastapi.testclient import TestClient
    pw=token_hex(32)
    with admin.begin() as c:install(c,pw)
    service=create_engine(admin.url.set(username=ROLE,password=pw),poolclass=NullPool,hide_parameters=True)
    checks=0
    try:
        with service.begin() as c:
            check_runtime_role(c)
            for sql in (f"SELECT * FROM {REQ}",f"SELECT * FROM {LINK}","SELECT * FROM public.commercial_outcome_reviews",f"INSERT INTO {APP} SELECT * FROM {APP} WHERE false",f"SELECT {FN}('canonical-issue')",
                        "UPDATE public.commercial_task_review_grants SET active=true WHERE false"):
                expect_sqlstate(c,sql,"42501");checks+=1
        key=Ed25519PrivateKey.generate()
        trust=verification_keys(key.public_key().public_bytes_raw().hex())
        def header(actor,org,epoch=2,role="ADMIN"):
            now=int(time.time())
            return {"Authorization":"Bearer "+jwt.encode(dict(sub=actor,org=org,role=role,epoch=epoch,iat=now,exp=now+300,iss=ISSUER,aud=AUDIENCE),key,algorithm="EdDSA",headers={"kid":KEY_ID})}
        ha,hb=header(A,ORG),header(B,BORG)
        app=FastAPI();app.include_router(make_router(service,trust,executor))
        url="/api/v1/reviewer-grants/requests"
        body=dict(task_id=NEW,reviewer_id=R,action="ISSUE",authority_ref=REF)
        with TestClient(app) as client:
            def post(path,payload,expected,headers=None):
                nonlocal checks
                resp=client.post(path,json=payload,headers=headers or {})
                require(resp.status_code==expected,"Grant administration HTTP mismatch: "+str(resp.status_code));checks+=1
                return resp.json()
            def read(headers,expected=200):
                nonlocal checks
                resp=client.get(url,headers=headers)
                require(resp.status_code==expected,"Grant list HTTP mismatch: "+str(resp.status_code));checks+=1
                if expected==200:
                    result=resp.json()
                    require(result["access_profile"]=="REVIEW_GRANT_READ_LAB" and result["mutation_enabled"] is False
                        and result["production_authorized"] is False and len(result["requests"])<=100,"Unsafe dashboard projection")
                    return result["requests"]
            def capabilities(headers,expected=200):
                nonlocal checks
                resp=client.get("/api/v1/reviewer-grants/capabilities",headers=headers)
                require(resp.status_code==expected,"Grant capability HTTP mismatch: "+str(resp.status_code));checks+=1
                if expected==200:
                    result=resp.json()
                    require(result["access_profile"]=="REVIEW_GRANT_CAPABILITY_LAB" and result["mutation_enabled"] is False
                        and result["production_authorized"] is False,"Capability unexpectedly enabled mutations")
                    return result
            def history(task,headers,expected=200):
                nonlocal checks
                resp=client.get("/api/v1/reviewer-grants/history/"+task,headers=headers)
                require(resp.status_code==expected,"Grant history HTTP mismatch: "+str(resp.status_code));checks+=1
                if expected==200:
                    result=resp.json()
                    require(result["access_profile"]=="REVIEW_GRANT_HISTORY_LAB"
                        and result["task_id"]==task and not any(result[k] for k in
                        ("mutation_enabled","historical_authority_verified","legacy_backfill_authorized","production_authorized")),
                        "Unsafe historical projection");checks+=1
                    require(set(result)=={"access_profile","task_id","documentary_receipts","linked_receipts","unlinked_receipts",
                        "exact_structural_bindings","inconsistent_bindings","linked_current_grant_inactive","linked_newer_current_version",
                        "mutation_enabled","historical_authority_verified","legacy_backfill_authorized","production_authorized"},
                        "Unexpected history disclosure");checks+=1
                    return result
            history(NEW,{},401)
            history(NEW,header(A,ORG,1),403)
            history(NEW,header(A,"foreign"),403)
            history(NEW,header(R,BORG,2,role="COMPLIANCE"),403)
            history("foreign-task",ha,403)
            for credentials in (ha,hb):
                historical=history(NEW,credentials)
                require(historical["documentary_receipts"]==historical["linked_receipts"]==historical["exact_structural_bindings"]==1
                    and historical["linked_current_grant_inactive"]==historical["linked_newer_current_version"]==1
                    and historical["unlinked_receipts"]==historical["inconsistent_bindings"]==0,"Historical grant scope mismatch");checks+=1
                require(history(FIRST,credentials)["documentary_receipts"]==0,"Foreign historical record exposed");checks+=1
            def flags(profile,rid):
                row=next(x for x in profile["request_actions"] if x["id"]==rid)
                return row["can_approve"],row["can_execute"]
            capabilities({},401)
            capabilities(header(A,ORG,1),403)
            capabilities(header(A,"foreign"),403)
            require(any(x["task_id"]==FIRST and x["action"]=="ISSUE" and x["expected_version"]==0 for x in capabilities(ha)["creation_options"]),"Absent grant issue option missing");checks+=1
            require(capabilities(hb)["creation_options"]==[],"Reviewer administrator can initiate");checks+=1
            read({},401)
            read(header(A,ORG,1),403)
            read(header(A,"foreign"),403)
            require(all(x["task_id"] in (NEW,FIRST) for x in read(ha)),"Foreign task exposed")
            read(hb)
            post(url,body,401)
            post(url,body,403,header(A,ORG,1))
            post(url,body,403,hb)
            post(url,{**body,"task_id":"foreign-task"},403,ha)
            post(url,{**body,"actor_id":B},422,ha)
            response=post(url,body,201,ha)
            rid=response["id"];approval={"request_digest":response["request_digest"]};path=url+"/"+rid+"/approval"
            with executor.begin() as c:expect_sqlstate(c,f"SELECT {FN}('{rid}')","42501");checks+=1
            require(flags(capabilities(ha),rid)==(False,False),"Initiator can approve own request");checks+=1
            require(flags(capabilities(hb),rid)==(True,False),"Independent approver capability missing");checks+=1
            post(path,approval,403,ha)
            post(path,{"request_digest":"0"*64},403,hb)
            post(path,approval,403,header(B,BORG,1))
            post(path,approval,201,hb)
            require(flags(capabilities(ha),rid)==(False,True),"Execution capability missing");checks+=1
            require(flags(capabilities(hb),rid)==(False,False),"Reviewer administrator can execute");checks+=1
            post(path,approval,403,hb)
            with executor.begin() as c:
                expect_sqlstate(c,f"SELECT {FN}('{rid}')","42501");checks+=1
                expect_sqlstate(c,f"SELECT {FN}('{rid}','{A}',2,9999999999)","42501");checks+=1
                expect_sqlstate(c,f"SELECT {EXECUTE}('{rid}','{A}','{ORG}',2,0,'{approval['request_digest']}')","42501");checks+=1
            with admin.connect() as c:
                require(scalar(c,f"SELECT count(*) FROM {REC} WHERE request_id=:id",{"id":rid})==0,"Bypass produced receipt");checks+=1
            execute_path=url+"/"+rid+"/execute"
            post(execute_path,approval,403,hb)
            post(execute_path,approval,403,header(A,ORG,1))
            post(execute_path,{"request_digest":"0"*64},403,ha)
            require(post(execute_path,approval,200,ha)["version"]==7,"Approved execution failed")
            post(execute_path,approval,403,ha)
            require(flags(capabilities(ha),rid)==(False,False),"Executed request remains actionable");checks+=1
            after_reissue=history(NEW,ha)
            require(after_reissue["exact_structural_bindings"]==1 and after_reissue["linked_newer_current_version"]==1
                and after_reissue["linked_current_grant_inactive"]==0,"Reissue changed historical binding");checks+=1
            first={**body,"task_id":FIRST}
            post(url,{**first,"action":"REVOKE"},403,ha)
            issued=post(url,first,201,ha)
            fp=url+"/"+issued["id"];fd={"request_digest":issued["request_digest"]}
            post(fp+"/execute",fd,403,ha)
            post(fp+"/approval",fd,201,hb)
            require(post(fp+"/execute",fd,200,ha)["version"]==1,"First issuance failed")
            revoked=post(url,{**first,"action":"REVOKE"},201,ha)
            rp=url+"/"+revoked["id"];rd={"request_digest":revoked["request_digest"]}
            post(rp+"/approval",rd,201,hb)
            require(post(rp+"/execute",rd,200,ha)["version"]==2,"First grant revocation failed")
            post(rp+"/execute",rd,403,ha)
            for credentials in (ha,hb):
                rows=read(credentials)
                result=next(x for x in rows if x["id"]==revoked["id"])
                require(result["state"]=="EXECUTED" and result["receipt"]["after_version"]==2
                    and result["receipt"]["request_digest"]==result["request_digest"],"Dashboard receipt mismatch")
            with admin.begin() as c:
                c.execute(text(f"UPDATE {AUTH} SET active=false WHERE actor_id=:a AND task_id=:t"),{"a":B,"t":FIRST})
            require(all(x["task_id"]!=FIRST for x in read(hb)),"Revoked authority exposed records");checks+=1
            require(all(x["id"] not in (issued["id"],revoked["id"]) for x in capabilities(hb)["request_actions"]),"Revoked authority exposed capabilities");checks+=1
            history(FIRST,hb,403)
            require(history(NEW,hb)["exact_structural_bindings"]==1,"Unrelated authority removal hid authorized history");checks+=1
            with admin.begin() as c:
                c.execute(text(f"UPDATE {AUTH} SET active=true WHERE actor_id=:a AND task_id=:t"),{"a":B,"t":FIRST})
        with admin.connect() as c:
            require(scalar(c,f"SELECT version FROM {VER} WHERE task_id=:t AND reviewer_id=:r",{"t":NEW,"r":R})==7,"Version not committed");checks+=1
            require(scalar(c,f"SELECT count(*) FROM {REC} WHERE request_id=:id",{"id":rid})==1,"Receipt missing");checks+=1
            require(tuple(c.execute(text(f"SELECT g.active,v.version FROM public.commercial_task_review_grants g JOIN {VER} v USING(task_id,reviewer_id) WHERE g.task_id=:t AND g.reviewer_id=:r"),{"t":FIRST,"r":R}).one())==(False,2),"First grant final state mismatch");checks+=1
        return checks
    finally:
        service.dispose()
        with admin.begin() as c:
            c.exec_driver_sql(f"DROP OWNED BY {ROLE}")
            c.exec_driver_sql(f"DROP ROLE {ROLE}")
