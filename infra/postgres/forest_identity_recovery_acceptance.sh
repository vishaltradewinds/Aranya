#!/bin/sh
# Fresh disposable contention database ONLY. No external storage, real accounts or role restoration.
set -eu
umask 077
SRC=aranya_lab
DST=aranya_forest_identity_restore
export PGOPTIONS='-c timezone=UTC'
[ "${POSTGRES_DB:-}" = "$SRC" ] && [ "${POSTGRES_USER:-}" = "$SRC" ] || exit 1
query() { psql -X -qAt -v ON_ERROR_STOP=1 -U "$SRC" -d "$1" -c "$2"; }
[ "$(query "$SRC" "SELECT current_database()||':'||current_user||':'||session_user")" = "$SRC:$SRC:$SRC" ]
[ "$(query "$SRC" "SELECT current_setting('server_version_num')::int BETWEEN 160000 AND 169999")" = t ]
[ "$(query "$SRC" 'SELECT version_num FROM public.alembic_version')" = 0033_forest_identity_consent ]
[ "$(query "$SRC" "SELECT count(*) FROM pg_database WHERE datname='$DST'")" = 0 ]
[ "$(query "$SRC" "SELECT count(*)=1 AND bool_and(id='synthetic-fi-org' AND org_type='FOREST_DEPARTMENT') FROM public.organizations")" = t ]
[ "$(query "$SRC" "SELECT count(*)=3 AND bool_and(id IN ('synthetic-fi-hq-a','synthetic-fi-hq-b','synthetic-fi-target') AND organization_id='synthetic-fi-org') FROM public.users")" = t ]
[ "$(query "$SRC" 'SELECT count(*) FROM public.forest_identity_receipts')" = 4 ]
[ "$(query "$SRC" "SELECT NOT u.active AND e.epoch=3 FROM public.users u JOIN public.forest_identity_epochs e ON e.user_id=u.id WHERE u.id='synthetic-fi-target'")" = t ]
work=$(mktemp -d)
created=0
cleanup() {
    failed=0
    if [ "$created" = 1 ]; then dropdb -U "$SRC" "$DST" || failed=1; fi
    rm -rf "$work"
    return "$failed"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
TABLES='alembic_version organizations users forest_identity_authorities forest_identity_requests forest_identity_approvals forest_identity_receipts forest_identity_bindings forest_identity_proofs forest_identity_epochs forest_identity_consents'
manifest() {
    for table in $TABLES; do
        printf '%s:' "$table"
        query "$1" "SELECT count(*)::text || ':' || encode(sha256(convert_to(coalesce(string_agg(to_jsonb(t)::text,chr(10) ORDER BY to_jsonb(t)::text COLLATE \"C\"),''),'UTF8')),'hex') FROM public.$table t"
    done
}
manifest "$SRC" > "$work/source.before"
pg_dump -U "$SRC" -d "$SRC" --format=custom --no-owner --no-privileges --file="$work/identity.dump"
[ -s "$work/identity.dump" ]
createdb -U "$SRC" -T template0 "$DST"
created=1
pg_restore -U "$SRC" -d "$DST" --exit-on-error --single-transaction --no-owner --no-privileges "$work/identity.dump"
manifest "$DST" > "$work/restored.before"
cmp -s "$work/source.before" "$work/restored.before"
for table in $TABLES; do
    if [ "$table" = forest_identity_consents ]; then
        [ "$(query "$DST" "SELECT count(*) FROM public.$table")" = 0 ]
    else
        [ "$(query "$DST" "SELECT count(*)>0 FROM public.$table")" = t ]
    fi
done
[ "$(query "$DST" "SELECT NOT u.active AND e.epoch=3 AND e.last_request_id='synthetic-fi-recovery-revoke' FROM public.users u JOIN public.forest_identity_epochs e ON e.user_id=u.id WHERE u.id='synthetic-fi-target'")" = t ]
[ "$(query "$DST" "SELECT string_agg(action||':'||after_epoch::text,',' ORDER BY after_epoch) FROM public.forest_identity_receipts")" = 'ENROLL:0,REVOKE:1,REACTIVATE:2,REVOKE:3' ]
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_receipts x JOIN public.forest_identity_requests r ON (x.request_id,x.target_id,x.action,x.request_digest)=(r.id,r.target_id,r.action,r.request_digest) JOIN public.forest_identity_approvals a ON (x.request_id,x.request_digest)=(a.request_id,a.request_digest) WHERE a.approver_id<>r.initiator_id AND a.approver_id<>r.target_id AND x.before_epoch IS NOT DISTINCT FROM r.expected_epoch")" = 4 ]
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_requests r LEFT JOIN public.forest_identity_receipts x ON x.request_id=r.id WHERE x.request_id IS NULL")" = 2 ]
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_proofs WHERE revoked")" = 1 ]
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_authorities WHERE NOT active")" = 1 ]
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_epochs e JOIN public.forest_identity_bindings b ON (e.user_id,e.binding_sha256)=(b.user_id,b.binding_sha256) JOIN public.forest_identity_receipts x ON (e.last_request_id,e.user_id,e.epoch)=(x.request_id,x.target_id,x.after_epoch) JOIN public.forest_identity_receipts initial ON (b.request_id,b.user_id,b.action)=(initial.request_id,initial.target_id,initial.action) WHERE initial.after_epoch=0 AND x.action='REVOKE'")" = 1 ]
[ "$(query "$DST" "SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgenabled='O' AND tgname IN ('aranya_protect_row','aranya_protect_truncate') AND tgrelid IN ('public.forest_identity_requests'::regclass,'public.forest_identity_approvals'::regclass,'public.forest_identity_receipts'::regclass,'public.forest_identity_bindings'::regclass,'public.forest_identity_consents'::regclass)")" = 10 ]
psql -X -q -v ON_ERROR_STOP=1 -U "$SRC" -d "$DST" <<'SQL'
DO $forest_recovery$
DECLARE t text; cmd text;
BEGIN
  FOREACH t IN ARRAY ARRAY['forest_identity_requests','forest_identity_approvals','forest_identity_receipts','forest_identity_bindings'] LOOP
    FOREACH cmd IN ARRAY ARRAY['UPDATE public.'||t||' SET '||
       CASE WHEN t='forest_identity_requests' THEN 'id=id' WHEN t='forest_identity_bindings' THEN 'user_id=user_id' ELSE 'request_id=request_id' END,
       'DELETE FROM public.'||t,'TRUNCATE public.'||t||' CASCADE'] LOOP
      BEGIN
        EXECUTE cmd;
        RAISE EXCEPTION 'Missing forest identity immutability protection';
      EXCEPTION WHEN check_violation THEN NULL;
      END;
    END LOOP;
  END LOOP;
END; $forest_recovery$;
SQL
manifest "$DST" > "$work/restored.after"
manifest "$SRC" > "$work/source.after"
cmp -s "$work/restored.before" "$work/restored.after"
cmp -s "$work/source.before" "$work/source.after"
cleanup
created=0
trap - EXIT
[ "$(query "$SRC" "SELECT count(*) FROM pg_database WHERE datname='$DST'")" = 0 ]
printf '%s\n' 'Forest identity recovery: 10 nonempty and 1 empty provenance manifest matched; 4 executed receipts; 2 unexecuted competing requests; revoked epoch 3; 10 guards; 12 mutation denials; source unchanged; restored temporary database removed; no production privileges or tokens restored.'
