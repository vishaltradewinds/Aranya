#!/bin/sh
# Fresh disposable authenticated provenance database ONLY. No external storage, real accounts or role restoration.
set -eu
umask 077
SRC=aranya_lab
DST=aranya_forest_consent_restore
export PGOPTIONS='-c timezone=UTC'
[ "${POSTGRES_DB:-}" = "$SRC" ] && [ "${POSTGRES_USER:-}" = "$SRC" ] || exit 1
query() { psql -X -qAt -v ON_ERROR_STOP=1 -U "$SRC" -d "$1" -c "$2"; }
[ "$(query "$SRC" "SELECT current_database()||':'||current_user||':'||session_user")" = "$SRC:$SRC:$SRC" ]
[ "$(query "$SRC" "SELECT current_setting('server_version_num')::int BETWEEN 160000 AND 169999")" = t ]
[ "$(query "$SRC" 'SELECT version_num FROM public.alembic_version')" = 0033_forest_identity_consent ]
[ "$(query "$SRC" "SELECT count(*) FROM pg_database WHERE datname='$DST'")" = 0 ]
[ "$(query "$SRC" "SELECT count(*)=1 AND bool_and(id='synthetic-fi-org' AND org_type='FOREST_DEPARTMENT') FROM public.organizations")" = t ]

[ "$(query "$SRC" "SELECT count(*)=5 AND bool_and(id IN ('synthetic-fi-hq-a','synthetic-fi-hq-b','synthetic-fi-target','synthetic-fi-root-a','synthetic-fi-root-b') AND organization_id='synthetic-fi-org') FROM public.users")" = t ]
[ "$(query "$SRC" 'SELECT count(*) FROM public.forest_identity_consents')" = 4 ]
[ "$(query "$SRC" 'SELECT count(*) FROM public.forest_identity_receipts')" = 4 ]
[ "$(query "$SRC" "SELECT NOT u.active AND e.epoch=1 FROM public.users u JOIN public.forest_identity_epochs e ON e.user_id=u.id WHERE u.id='synthetic-fi-target'")" = t ]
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
pg_dump -U "$SRC" -d "$SRC" --format=custom --no-owner --no-privileges --file="$work/consent.dump"
[ -s "$work/identity.dump" ]
createdb -U "$SRC" -T template0 "$DST"
created=1
pg_restore -U "$SRC" -d "$DST" --exit-on-error --single-transaction --no-owner --no-privileges "$work/identity.dump"
manifest "$DST" > "$work/restored.before"
cmp -s "$work/source.before" "$work/restored.before"

for table in $TABLES; do
    [ "$(query "$DST" "SELECT count(*)>0 FROM public.$table")" = t ]
done
[ "$(query "$DST" 'SELECT count(*) FROM public.forest_identity_consents')" = 4 ]
[ "$(query "$DST" 'SELECT count(*) FROM public.forest_identity_receipts')" = 4 ]
[ "$(query "$DST" "SELECT NOT u.active AND e.epoch=1 AND e.last_request_id='synthetic-fi-auth-revoke' FROM public.users u JOIN public.forest_identity_epochs e ON e.user_id=u.id WHERE u.id='synthetic-fi-target'")" = t ]
[ "$(query "$DST" "SELECT string_agg(action||':'||after_epoch::text,',' ORDER BY after_epoch) FROM public.forest_identity_receipts WHERE target_id='synthetic-fi-target'")" = 'ENROLL:0,REVOKE:1' ]
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_consents c JOIN public.forest_identity_requests r ON (c.request_id,c.target_id,c.action,c.request_digest)=(r.id,r.target_id,r.action,r.request_digest) JOIN public.forest_identity_approvals a ON (c.request_id,c.request_digest)=(a.request_id,a.request_digest) JOIN public.forest_identity_receipts h ON (c.actor_receipt_id,c.actor_id,c.actor_epoch)=(h.request_id,h.target_id,h.after_epoch) JOIN public.forest_identity_receipts x ON (c.request_id,c.target_id,c.action,c.request_digest)=(x.request_id,x.target_id,x.action,x.request_digest) JOIN public.forest_identity_authorities d ON d.id=c.authority_id JOIN public.forest_identity_proofs p ON p.request_id=c.actor_receipt_id WHERE c.actor_epoch=0 AND c.recorded_at<=x.executed_at AND c.session_expires>x.executed_at AND c.delegation_sha256=d.delegation_evidence_sha256 AND c.proof_sha256=p.provider_evidence_sha256 AND ((c.stage='REQUEST' AND c.actor_id=r.initiator_id AND c.authority_id=r.initiator_authority_id) OR (c.stage='APPROVE' AND c.actor_id=a.approver_id AND c.authority_id=a.authority_id AND c.recorded_at=a.approved_at))")" = 4 ]
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_consents c JOIN public.forest_identity_proofs p ON p.request_id=c.actor_receipt_id WHERE p.revoked")" = 2 ]
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_consents c JOIN public.forest_identity_authorities d ON d.id=c.authority_id WHERE NOT d.active")" = 1 ]
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_consents WHERE actor_id LIKE 'synthetic-fi-root-%'")" = 0 ]
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_epochs WHERE user_id LIKE 'synthetic-fi-root-%'")" = 0 ]
[ "$(query "$DST" "SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgenabled='O' AND tgrelid='public.forest_identity_consents'::regclass AND tgname IN ('fi_validate_consent','aranya_protect_row','aranya_protect_truncate')")" = 3 ]
psql -X -q -v ON_ERROR_STOP=1 -U "$SRC" -d "$DST" <<'SQL'
DO $consent_restore$
DECLARE cmd text;
BEGIN
  FOREACH cmd IN ARRAY ARRAY[
    'UPDATE public.forest_identity_consents SET actor_epoch=actor_epoch',
    'DELETE FROM public.forest_identity_consents',
    'TRUNCATE public.forest_identity_consents',
    'INSERT INTO public.forest_identity_consents SELECT * FROM public.forest_identity_consents WHERE stage=''APPROVE'' LIMIT 1']
  LOOP
    BEGIN
      EXECUTE cmd;
      RAISE EXCEPTION 'Missing restored consent guard';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
  END LOOP;
END; $consent_restore$;
SQL
manifest "$DST" > "$work/restored.after"
manifest "$SRC" > "$work/source.after"
cmp -s "$work/restored.before" "$work/restored.after"
cmp -s "$work/source.before" "$work/source.after"
cleanup
created=0
trap - EXIT
[ "$(query "$SRC" "SELECT count(*) FROM pg_database WHERE datname='$DST'")" = 0 ]
printf '%s\n' 'Authenticated provenance recovery: 11 populated manifests matched; 4 linked consent records and 4 receipts; revoked target epoch 1; historical proof and delegation revocation preserved; 3 restored guards and 4 mutation/invalid-insert denials; source unchanged; temporary DB removed; no credentials restored.'
