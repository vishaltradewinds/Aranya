"""Restricted canonical dashboard projection; synthetic qualification only."""
from sqlalchemy import text
from .commercial_identity_canonical_probe import DATABASE,HTTP_ROLE,SCHEMA,OWNER,ORG
from .db_security_probe import require
LIST=SCHEMA+".dashboard"
RECEIPT=SCHEMA+".dashboard_receipt"

def install(c):
    require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,"aranya_lab","aranya_lab"),"Wrong fixture")
    c.exec_driver_sql(f"""CREATE FUNCTION {LIST}(p_actor text,p_org text,p_epoch bigint,p_exp bigint)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $dashboard_body$
      DECLARE grants jsonb; records jsonb;
      BEGIN
        IF session_user<>'{HTTP_ROLE}' OR p_org<>'{ORG}' OR p_exp<=extract(epoch FROM clock_timestamp())
           THEN RAISE EXCEPTION 'Administration denied' USING ERRCODE='42501'; END IF;
        PERFORM u.id FROM public.users u JOIN public.organizations o ON o.id=u.organization_id
          JOIN public.commercial_identity_epochs e ON e.user_id=u.id
          WHERE u.id=p_actor AND u.organization_id=p_org AND u.active AND u.role='ADMIN'
          AND o.org_type='COMMERCIAL' AND e.epoch=p_epoch FOR SHARE OF u,o,e;
        IF NOT FOUND THEN RAISE EXCEPTION 'Administration denied' USING ERRCODE='42501'; END IF;
        SELECT jsonb_agg(jsonb_build_object('action',g.scope,'authority_ref',g.authority_ref) ORDER BY g.scope,g.authority_ref)
          INTO grants FROM (SELECT scope,authority_ref FROM public.commercial_identity_authorities
          WHERE user_id=p_actor AND organization_id=p_org AND active AND valid_from<=clock_timestamp()
          AND valid_until>clock_timestamp() ORDER BY scope,authority_ref LIMIT 100) g;
        IF grants IS NULL THEN RAISE EXCEPTION 'Administration denied' USING ERRCODE='42501'; END IF;
        SELECT coalesce(jsonb_agg(to_jsonb(v) ORDER BY v.created_at DESC,v.id),'[]'::jsonb) INTO records
        FROM (SELECT r.id,r.action,r.target_id,r.created_at,r.expires_at,r.request_digest,r.authority_ref,r.target_role,r.expected_epoch,r.identity_binding,
          CASE WHEN x.request_id IS NOT NULL THEN 'EXECUTED' WHEN r.expires_at<=clock_timestamp() THEN 'EXPIRED'
            WHEN a.request_id IS NOT NULL THEN 'APPROVED' ELSE 'PENDING' END AS state,
          (x.request_id IS NULL AND a.request_id IS NULL AND r.expires_at>clock_timestamp()
           AND p_actor NOT IN(r.initiator_id,r.target_id)
           AND (r.action<>'INVITE' OR EXISTS(SELECT 1 FROM public.commercial_identity_enrollment_proofs p
             WHERE p.request_id=r.id AND p.binding=r.identity_binding AND NOT p.revoked
             AND p.verified_at<=clock_timestamp() AND p.valid_until>clock_timestamp()))) AS can_approve,
          (x.request_id IS NULL AND a.request_id IS NOT NULL AND r.expires_at>clock_timestamp()
           AND p_actor=r.initiator_id AND a.approver_id NOT IN(r.initiator_id,r.target_id)
           AND (r.action<>'INVITE' OR EXISTS(SELECT 1 FROM public.commercial_identity_enrollment_proofs p
             WHERE p.request_id=r.id AND p.binding=r.identity_binding AND NOT p.revoked
             AND p.verified_at<=clock_timestamp() AND p.valid_until>clock_timestamp()))) AS can_execute
          FROM public.commercial_identity_requests r
          LEFT JOIN public.commercial_identity_approvals a ON a.request_id=r.id
          LEFT JOIN public.commercial_identity_execution_receipts x ON x.request_id=r.id
          WHERE r.organization_id=p_org AND EXISTS(SELECT 1 FROM public.commercial_identity_authorities g
            WHERE g.user_id=p_actor AND g.organization_id=p_org AND g.scope=r.action AND g.authority_ref=r.authority_ref
            AND g.active AND g.valid_from<=clock_timestamp() AND g.valid_until>clock_timestamp())
          ORDER BY r.created_at DESC,r.id LIMIT 100) v;
        IF p_exp<=extract(epoch FROM clock_timestamp()) THEN RAISE EXCEPTION 'Administration denied' USING ERRCODE='42501'; END IF;
        RETURN jsonb_build_object('requests',records,'mutation_enabled',true,'access_profile','GOVERNED_IDENTITY_LAB',
          'creation_authorities',grants,'session_expires',p_exp,'production_authorized',false);
      END $dashboard_body$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {RECEIPT}(p_id text,p_actor text,p_org text,p_epoch bigint,p_exp bigint)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $dashboard_receipt$
      DECLARE result jsonb;
      BEGIN
        PERFORM {LIST}(p_actor,p_org,p_epoch,p_exp);
        SELECT to_jsonb(x) INTO result FROM public.commercial_identity_execution_receipts x
          JOIN public.commercial_identity_requests r ON r.id=x.request_id
          WHERE r.id=p_id AND r.organization_id=p_org AND EXISTS(SELECT 1 FROM public.commercial_identity_authorities g
            WHERE g.user_id=p_actor AND g.organization_id=p_org AND g.scope=r.action AND g.authority_ref=r.authority_ref
            AND g.active AND g.valid_from<=clock_timestamp() AND g.valid_until>clock_timestamp());
        IF result IS NULL OR p_exp<=extract(epoch FROM clock_timestamp())
          THEN RAISE EXCEPTION 'Receipt denied' USING ERRCODE='42501'; END IF;
        RETURN result;
      END $dashboard_receipt$""")
    for fn,sig in ((LIST,"text,text,bigint,bigint"),(RECEIPT,"text,text,text,bigint,bigint")):
        c.exec_driver_sql(f"ALTER FUNCTION {fn}({sig}) OWNER TO {OWNER}")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}({sig}) FROM PUBLIC")
        c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {fn}({sig}) TO {HTTP_ROLE}")
