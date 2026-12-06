#!/bin/sh
# Disposable database only; synthetic rows, no personal data or production privileges.
set -eu
umask 077
BASE=aranya_lab
SRC=aranya_identity_recovery_source
DST=aranya_identity_recovery_target
export PGOPTIONS='-c timezone=UTC'
[ "${POSTGRES_DB:-}" = "$BASE" ] && [ "${POSTGRES_USER:-}" = "$BASE" ] || exit 1
query() { psql -X -qAt -v ON_ERROR_STOP=1 -U "$BASE" -d "$1" -c "$2"; }
[ "$(query "$BASE" "SELECT current_database()||':'||current_user||':'||session_user")" = "$BASE:$BASE:$BASE" ]
[ "$(query "$BASE" "SELECT current_setting('server_version_num')::int BETWEEN 160000 AND 169999")" = t ]
[ "$(query "$BASE" 'SELECT version_num FROM public.alembic_version')" = 0030_commercial_review_grants ]
[ "$(query "$BASE" "SELECT count(*) FROM pg_database WHERE datname IN ('$SRC','$DST')")" = 0 ]
work=$(mktemp -d)
source_created=0
target_created=0
cleanup() {
    failed=0
    if [ "$target_created" = 1 ]; then dropdb -U "$BASE" "$DST" || failed=1; fi
    if [ "$source_created" = 1 ]; then dropdb -U "$BASE" "$SRC" || failed=1; fi
    rm -rf "$work"
    return "$failed"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
TABLES='organizations users commercial_identity_epochs commercial_identity_authorities commercial_identity_requests commercial_identity_approvals commercial_identity_execution_receipts commercial_identity_bindings commercial_identity_enrollment_proofs'
manifest() {
    for table in $TABLES; do
        printf '%s:' "$table"
        query "$1" "SELECT count(*)::text || ':' || encode(sha256(convert_to(coalesce(string_agg(to_jsonb(t)::text,chr(10) ORDER BY to_jsonb(t)::text COLLATE \"C\"),''),'UTF8')),'hex') FROM public.$table t"
    done
}
manifest "$BASE" > "$work/base.before"
# Copy schema only, not departmental data; original database stays untouched.
pg_dump -U "$BASE" -d "$BASE" --schema-only --format=custom --no-owner --no-privileges --file="$work/schema.dump"
createdb -U "$BASE" -T template0 "$SRC"
source_created=1
pg_restore -U "$BASE" -d "$SRC" --exit-on-error --single-transaction --no-owner --no-privileges "$work/schema.dump"
psql -X -q -v ON_ERROR_STOP=1 -U "$BASE" -d "$SRC" <<'SQL'
BEGIN;
INSERT INTO public.organizations(id,name,org_type,created_at)
VALUES ('recovery-org','Synthetic recovery organization','COMMERCIAL',now());
INSERT INTO public.users(id,organization_id,name,role,active,created_at) VALUES
('recovery-a','recovery-org','Synthetic administrator A','ADMIN',true,now()),
('recovery-b','recovery-org','Synthetic administrator B','ADMIN',true,now()),
('recovery-user','recovery-org','Synthetic stakeholder','PRODUCER',false,now());
INSERT INTO public.commercial_identity_epochs VALUES ('recovery-a',2),('recovery-b',2),('recovery-user',2);
INSERT INTO public.commercial_identity_authorities
(id,user_id,organization_id,authority_ref,scope,valid_from,valid_until,active) VALUES
('recovery-g1','recovery-a','recovery-org','fixture-authority','INVITE',now()-interval '1 day',now()+interval '1 day',true),
('recovery-g2','recovery-b','recovery-org','fixture-authority','INVITE',now()-interval '1 day',now()+interval '1 day',true),
('recovery-g3','recovery-a','recovery-org','fixture-authority','REVOKE',now()-interval '2 days',now()-interval '1 day',false);
INSERT INTO public.commercial_identity_requests
(id,organization_id,initiator_id,target_id,action,target_role,identity_binding,authority_ref,request_digest,created_at,expires_at)
VALUES ('recovery-invite','recovery-org','recovery-a','recovery-user','INVITE','PRODUCER',repeat('a',64),'fixture-authority',repeat('b',64),now()-interval '3 hours',now()+interval '1 hour');
INSERT INTO public.commercial_identity_requests
(id,organization_id,initiator_id,target_id,action,expected_epoch,authority_ref,request_digest,created_at,expires_at) VALUES
('recovery-activate','recovery-org','recovery-a','recovery-user','ACTIVATE',0,'fixture-authority',repeat('c',64),now()-interval '2 hours',now()+interval '1 hour'),
('recovery-revoke','recovery-org','recovery-a','recovery-user','REVOKE',1,'fixture-authority',repeat('d',64),now()-interval '1 hour',now()+interval '1 hour');
INSERT INTO public.commercial_identity_approvals VALUES
('recovery-invite','recovery-b',repeat('b',64),now()-interval '3 hours'+interval '1 minute'),
('recovery-activate','recovery-b',repeat('c',64),now()-interval '2 hours'+interval '1 minute'),
('recovery-revoke','recovery-b',repeat('d',64),now()-interval '1 hour'+interval '1 minute');
INSERT INTO public.commercial_identity_execution_receipts
(request_id,target_id,request_digest,result_digest,before_epoch,after_epoch,executed_at) VALUES
('recovery-invite','recovery-user',repeat('b',64),repeat('e',64),NULL,0,now()-interval '3 hours'+interval '2 minutes'),
('recovery-activate','recovery-user',repeat('c',64),repeat('f',64),0,1,now()-interval '2 hours'+interval '2 minutes'),
('recovery-revoke','recovery-user',repeat('d',64),repeat('1',64),1,2,now()-interval '1 hour'+interval '2 minutes');
INSERT INTO public.commercial_identity_bindings(user_id,binding,request_id,bound_at)
VALUES ('recovery-user',repeat('a',64),'recovery-invite',now()-interval '3 hours'+interval '2 minutes');
INSERT INTO public.commercial_identity_enrollment_proofs
(request_id,binding,provider_reference,verified_at,valid_until,revoked)
VALUES ('recovery-invite',repeat('a',64),'synthetic-proof-reference',now()-interval '4 hours',now()+interval '1 hour',true);
COMMIT;
SQL
manifest "$SRC" > "$work/source.before"
pg_dump -U "$BASE" -d "$SRC" --format=custom --no-owner --no-privileges --file="$work/identity.dump"
[ -s "$work/identity.dump" ]
createdb -U "$BASE" -T template0 "$DST"
target_created=1
pg_restore -U "$BASE" -d "$DST" --exit-on-error --single-transaction --no-owner --no-privileges "$work/identity.dump"
manifest "$DST" > "$work/restored.before"
cmp -s "$work/source.before" "$work/restored.before"
for table in $TABLES; do
    [ "$(query "$DST" "SELECT count(*)>0 FROM public.$table")" = t ]
done
[ "$(query "$DST" "SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgenabled='O' AND tgname IN ('aranya_protect_row','aranya_protect_truncate') AND tgrelid IN ('public.commercial_identity_requests'::regclass,'public.commercial_identity_approvals'::regclass,'public.commercial_identity_execution_receipts'::regclass,'public.commercial_identity_bindings'::regclass)")" = 8 ]
[ "$(query "$DST" "SELECT NOT u.active AND e.epoch=2 FROM public.users u JOIN public.commercial_identity_epochs e ON e.user_id=u.id WHERE u.id='recovery-user'")" = t ]
[ "$(query "$DST" "SELECT count(*) FROM public.commercial_identity_execution_receipts e JOIN public.commercial_identity_requests r ON (r.id,r.request_digest)=(e.request_id,e.request_digest) JOIN public.commercial_identity_approvals a ON (a.request_id,a.request_digest)=(e.request_id,e.request_digest) WHERE a.approver_id<>r.initiator_id AND a.approver_id<>r.target_id AND e.target_id=r.target_id")" = 3 ]
[ "$(query "$DST" "SELECT count(*) FROM public.commercial_identity_bindings b JOIN public.commercial_identity_enrollment_proofs p USING(request_id,binding) WHERE p.revoked AND b.user_id='recovery-user'")" = 1 ]
[ "$(query "$DST" "SELECT count(*) FROM public.commercial_identity_authorities WHERE NOT active AND valid_until<now()")" = 1 ]
# The restored immutable tables must actually reject mutations, not just list triggers.
psql -X -q -v ON_ERROR_STOP=1 -U "$BASE" -d "$DST" <<'SQL'
DO $identity_recovery$
DECLARE t text; cmd text;
BEGIN
  FOREACH t IN ARRAY ARRAY['commercial_identity_requests','commercial_identity_approvals','commercial_identity_execution_receipts','commercial_identity_bindings'] LOOP
    FOREACH cmd IN ARRAY ARRAY['UPDATE public.'||t||' SET '||
       CASE WHEN t='commercial_identity_requests' THEN 'id=id' WHEN t='commercial_identity_bindings' THEN 'user_id=user_id' ELSE 'request_id=request_id' END,
       'DELETE FROM public.'||t,'TRUNCATE public.'||t||' CASCADE'] LOOP
      BEGIN
        EXECUTE cmd;
        RAISE EXCEPTION 'Missing identity immutability protection';
      EXCEPTION WHEN check_violation THEN NULL;
      END;
    END LOOP;
  END LOOP;
END $identity_recovery$;
SQL
manifest "$DST" > "$work/restored.after"
manifest "$SRC" > "$work/source.after"
manifest "$BASE" > "$work/base.after"
cmp -s "$work/restored.before" "$work/restored.after"
cmp -s "$work/source.before" "$work/source.after"
cmp -s "$work/base.before" "$work/base.after"
cleanup
source_created=0
target_created=0
trap - EXIT
[ "$(query "$BASE" "SELECT count(*) FROM pg_database WHERE datname IN ('$SRC','$DST')")" = 0 ]
printf '%s\n' 'Populated identity recovery: 9 nonempty table manifests matched; 8 guards restored; 12 mutation denials; epoch and revocation state, approval links, proof binding and authority state preserved; source unchanged; temporary databases removed; synthetic fixtures only.'
