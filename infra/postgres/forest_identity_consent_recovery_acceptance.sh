#!/bin/sh
# Fresh disposable authenticated provenance database ONLY. No external storage, real accounts or role restoration.
set -eu
umask 077
SRC=aranya_lab
DST=aranya_forest_consent_restore
export PGOPTIONS='-c timezone=UTC'
[ "${POSTGRES_DB:-}" = "$SRC" ] && [ "${POSTGRES_USER:-}" = "$SRC" ] || { printf '%s\n' 'Consent recovery failed: acceptance check 1 (script line 8)' >&2; exit 1; }
query() { psql -X -qAt -v ON_ERROR_STOP=1 -U "$SRC" -d "$1" -c "$2"; }
[ "$(query "$SRC" "SELECT current_database()||':'||current_user||':'||session_user")" = "$SRC:$SRC:$SRC" ] || { printf '%s\n' 'Consent recovery failed: acceptance check 2 (script line 10)' >&2; exit 1; }
[ "$(query "$SRC" "SELECT current_setting('server_version_num')::int BETWEEN 160000 AND 169999")" = t ] || { printf '%s\n' 'Consent recovery failed: acceptance check 3 (script line 11)' >&2; exit 1; }
[ "$(query "$SRC" 'SELECT version_num FROM public.alembic_version')" = 0033_forest_identity_consent ] || { printf '%s\n' 'Consent recovery failed: acceptance check 4 (script line 12)' >&2; exit 1; }
[ "$(query "$SRC" "SELECT count(*) FROM pg_database WHERE datname='$DST'")" = 0 ] || { printf '%s\n' 'Consent recovery failed: acceptance check 5 (script line 13)' >&2; exit 1; }
[ "$(query "$SRC" "SELECT count(*)=1 AND bool_and(id='synthetic-fi-org' AND org_type='FOREST_DEPARTMENT') FROM public.organizations")" = t ] || { printf '%s\n' 'Consent recovery failed: acceptance check 6 (script line 14)' >&2; exit 1; }

[ "$(query "$SRC" "SELECT count(*)=5 AND bool_and(id IN ('synthetic-fi-hq-a','synthetic-fi-hq-b','synthetic-fi-target','synthetic-fi-root-a','synthetic-fi-root-b') AND organization_id='synthetic-fi-org') FROM public.users")" = t ] || { printf '%s\n' 'Consent recovery failed: acceptance check 7 (script line 16)' >&2; exit 1; }
[ "$(query "$SRC" 'SELECT count(*) FROM public.forest_identity_consents')" = 4 ] || { printf '%s\n' 'Consent recovery failed: acceptance check 8 (script line 17)' >&2; exit 1; }
[ "$(query "$SRC" 'SELECT count(*) FROM public.forest_identity_receipts')" = 4 ] || { printf '%s\n' 'Consent recovery failed: acceptance check 9 (script line 18)' >&2; exit 1; }
[ "$(query "$SRC" "SELECT NOT u.active AND e.epoch=1 FROM public.users u JOIN public.forest_identity_epochs e ON e.user_id=u.id WHERE u.id='synthetic-fi-target'")" = t ] || { printf '%s\n' 'Consent recovery failed: acceptance check 10 (script line 19)' >&2; exit 1; }
work=$(mktemp -d)
archive="$work/consent.dump"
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
pg_dump -U "$SRC" -d "$SRC" --format=custom --no-owner --no-privileges --file="$archive"
[ -s "$archive" ] || { printf '%s\n' 'Consent recovery failed: acceptance check 11 (script line 39)' >&2; exit 1; }
createdb -U "$SRC" -T template0 "$DST"
created=1
pg_restore -U "$SRC" -d "$DST" --exit-on-error --single-transaction --no-owner --no-privileges "$archive"
manifest "$DST" > "$work/restored.before"
cmp -s "$work/source.before" "$work/restored.before" || { printf "%s\n" "Consent recovery failed: source/restored manifests differ" >&2; exit 1; }

for table in $TABLES; do
    [ "$(query "$DST" "SELECT count(*)>0 FROM public.$table")" = t ] || { printf '%s\n' 'Consent recovery failed: acceptance check 12 (script line 47)' >&2; exit 1; }
done
[ "$(query "$DST" 'SELECT count(*) FROM public.forest_identity_consents')" = 4 ] || { printf '%s\n' 'Consent recovery failed: acceptance check 13 (script line 49)' >&2; exit 1; }
[ "$(query "$DST" 'SELECT count(*) FROM public.forest_identity_receipts')" = 4 ] || { printf '%s\n' 'Consent recovery failed: acceptance check 14 (script line 50)' >&2; exit 1; }
[ "$(query "$DST" "SELECT NOT u.active AND e.epoch=1 AND e.last_request_id='synthetic-fi-auth-revoke' FROM public.users u JOIN public.forest_identity_epochs e ON e.user_id=u.id WHERE u.id='synthetic-fi-target'")" = t ] || { printf '%s\n' 'Consent recovery failed: acceptance check 15 (script line 51)' >&2; exit 1; }
[ "$(query "$DST" "SELECT string_agg(action||':'||after_epoch::text,',' ORDER BY after_epoch) FROM public.forest_identity_receipts WHERE target_id='synthetic-fi-target'")" = 'ENROLL:0,REVOKE:1' ] || { printf '%s\n' 'Consent recovery failed: acceptance check 16 (script line 52)' >&2; exit 1; }
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_consents c JOIN public.forest_identity_requests r ON (c.request_id,c.target_id,c.action,c.request_digest)=(r.id,r.target_id,r.action,r.request_digest) JOIN public.forest_identity_approvals a ON (c.request_id,c.request_digest)=(a.request_id,a.request_digest) JOIN public.forest_identity_receipts h ON (c.actor_receipt_id,c.actor_id,c.actor_epoch)=(h.request_id,h.target_id,h.after_epoch) JOIN public.forest_identity_receipts x ON (c.request_id,c.target_id,c.action,c.request_digest)=(x.request_id,x.target_id,x.action,x.request_digest) JOIN public.forest_identity_authorities d ON d.id=c.authority_id JOIN public.forest_identity_proofs p ON p.request_id=c.actor_receipt_id WHERE c.actor_epoch=0 AND c.recorded_at<=x.executed_at AND c.session_expires>x.executed_at AND c.delegation_sha256=d.delegation_evidence_sha256 AND c.proof_sha256=p.provider_evidence_sha256 AND ((c.stage='REQUEST' AND c.actor_id=r.initiator_id AND c.authority_id=r.initiator_authority_id) OR (c.stage='APPROVE' AND c.actor_id=a.approver_id AND c.authority_id=a.authority_id AND c.recorded_at=a.approved_at))")" = 4 ] || { printf '%s\n' 'Consent recovery failed: acceptance check 17 (script line 53)' >&2; exit 1; }
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_consents c JOIN public.forest_identity_proofs p ON p.request_id=c.actor_receipt_id WHERE p.revoked")" = 2 ] || { printf '%s\n' 'Consent recovery failed: acceptance check 18 (script line 54)' >&2; exit 1; }
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_consents c JOIN public.forest_identity_authorities d ON d.id=c.authority_id WHERE NOT d.active")" = 1 ] || { printf '%s\n' 'Consent recovery failed: acceptance check 19 (script line 55)' >&2; exit 1; }
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_consents WHERE actor_id LIKE 'synthetic-fi-root-%'")" = 0 ] || { printf '%s\n' 'Consent recovery failed: acceptance check 20 (script line 56)' >&2; exit 1; }
[ "$(query "$DST" "SELECT count(*) FROM public.forest_identity_epochs WHERE user_id LIKE 'synthetic-fi-root-%'")" = 0 ] || { printf '%s\n' 'Consent recovery failed: acceptance check 21 (script line 57)' >&2; exit 1; }
[ "$(query "$DST" "SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgenabled='O' AND tgrelid='public.forest_identity_consents'::regclass AND tgname IN ('fi_validate_consent','aranya_protect_row','aranya_protect_truncate')")" = 3 ] || { printf '%s\n' 'Consent recovery failed: acceptance check 22 (script line 58)' >&2; exit 1; }
psql -X -q -v ON_ERROR_STOP=1 -U "$SRC" -d "$DST" <<'SQL'
DO $consent_restore$
DECLARE cmd text;
BEGIN
  FOREACH cmd IN ARRAY ARRAY[
    'UPDATE public.forest_identity_consents SET actor_epoch=actor_epoch',
    'DELETE FROM public.forest_identity_consents',
    'TRUNCATE public.forest_identity_consents',
    'INSERT INTO public.forest_identity_consents SELECT * FROM public.forest_identity_consents WHERE stage=''APPROVE'' AND request_id=''synthetic-fi-auth-revoke''']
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
cmp -s "$work/restored.before" "$work/restored.after" || { printf "%s\n" "Consent recovery failed: restored records changed" >&2; exit 1; }
cmp -s "$work/source.before" "$work/source.after" || { printf "%s\n" "Consent recovery failed: source records changed" >&2; exit 1; }
cleanup
created=0
trap - EXIT
[ "$(query "$SRC" "SELECT count(*) FROM pg_database WHERE datname='$DST'")" = 0 ] || { printf '%s\n' 'Consent recovery failed: acceptance check 23 (script line 84)' >&2; exit 1; }
printf '%s\n' 'Authenticated provenance recovery: 11 populated manifests matched; 4 linked consent records and 4 receipts; revoked target epoch 1; historical proof and delegation revocation preserved; 3 restored guards and 4 mutation/invalid-insert denials; source unchanged; temporary DB removed; no credentials restored.'
