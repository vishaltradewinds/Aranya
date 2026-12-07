#!/bin/sh
# Disposable populated grant recovery, no production databases or data.
set -eu
umask 077
BASE=aranya_lab
SRC=aranya_grant_recovery_source
DST=aranya_grant_recovery_target
export PGOPTIONS='-c timezone=UTC'
[ "${POSTGRES_DB:-}" = "$BASE" ] && [ "${POSTGRES_USER:-}" = "$BASE" ] || exit 1
query() { psql -X -qAt -v ON_ERROR_STOP=1 -U "$BASE" -d "$1" -c "$2"; }
[ "$(query "$BASE" "SELECT current_database()||':'||current_user||':'||session_user")" = "$BASE:$BASE:$BASE" ]
[ "$(query "$BASE" "SELECT current_setting('server_version_num')::int BETWEEN 160000 AND 169999")" = t ]
[ "$(query "$BASE" "SELECT count(*) FROM pg_database WHERE datname='$SRC'")" = 1 ]
[ "$(query "$BASE" "SELECT count(*) FROM pg_database WHERE datname='$DST'")" = 0 ]
[ "$(query "$SRC" "SELECT count(*) FROM public.commercial_review_grant_receipts")" = 6 ]
work=$(mktemp -d)
target_created=0
cleanup() {
    failed=0
    if [ "$target_created" = 1 ]; then dropdb -U "$BASE" "$DST" || failed=1; fi
    dropdb -U "$BASE" "$SRC" || failed=1
    rm -rf "$work"
    return "$failed"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
BASE_TABLES='organizations users journeys commercial_journey_scope work_tasks evidence_objects commercial_task_evidence work_outcomes commercial_outcome_manifests commercial_task_review_grants commercial_outcome_reviews'
TABLES="$BASE_TABLES commercial_review_grant_authorities commercial_review_grant_requests commercial_review_grant_approvals commercial_review_grant_receipts commercial_review_grant_versions"
manifest() {
    for table in $2; do
        printf '%s:' "$table"
        query "$1" "SELECT count(*)::text || ':' || encode(sha256(convert_to(coalesce(string_agg(to_jsonb(t)::text,chr(10) ORDER BY to_jsonb(t)::text COLLATE \"C\"),''),'UTF8')),'hex') FROM public.$table t"
    done
}
manifest "$BASE" "$BASE_TABLES" > "$work/base.before"
manifest "$SRC" "$TABLES" > "$work/source.before"
pg_dump -U "$BASE" -d "$SRC" --format=custom --no-owner --no-privileges --file="$work/grants.dump"
[ -s "$work/grants.dump" ]
createdb -U "$BASE" -T template0 "$DST"
target_created=1
pg_restore -U "$BASE" -d "$DST" --exit-on-error --single-transaction --no-owner --no-privileges "$work/grants.dump"
manifest "$DST" "$TABLES" > "$work/restored.before"
[ "$(query "$DST" 'SELECT version_num FROM public.alembic_version')" = 0033_forest_identity_consent ]
[ "$(query "$DST" 'SELECT count(*) FROM public.commercial_review_grant_documentary_links')" = 0 ]
[ "$(query "$DST" "SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgenabled='O' AND tgrelid='public.commercial_review_grant_documentary_links'::regclass")" = 2 ]
cmp -s "$work/source.before" "$work/restored.before"
for table in $TABLES; do
    [ "$(query "$DST" "SELECT count(*)>0 FROM public.$table")" = t ]
done
[ "$(query "$DST" "SELECT count(*) FROM public.commercial_review_grant_receipts")" = 6 ]
[ "$(query "$DST" "SELECT count(*) FROM public.commercial_review_grant_receipts r JOIN public.commercial_review_grant_receipts p ON p.task_id=r.task_id AND p.reviewer_id=r.reviewer_id AND p.after_version=r.before_version AND p.after_digest=r.before_digest")" = 5 ]
[ "$(query "$DST" "SELECT count(*) FROM public.commercial_review_grant_versions v JOIN public.commercial_review_grant_receipts r ON (v.last_request_id,v.task_id,v.reviewer_id,v.version,v.grant_digest)=(r.request_id,r.task_id,r.reviewer_id,r.after_version,r.after_digest) JOIN public.commercial_task_review_grants g ON g.task_id=v.task_id AND g.reviewer_id=v.reviewer_id WHERE v.version=6 AND NOT g.active")" = 1 ]
[ "$(query "$DST" "SELECT count(*) FROM public.commercial_outcome_reviews r JOIN public.work_outcomes o ON r.outcome_id=o.id JOIN public.commercial_task_review_grants g ON g.task_id=r.task_id AND g.reviewer_id=r.reviewer_id WHERE o.state='DOCUMENTED' AND NOT g.active AND r.authority_ref=g.authority_ref")" = 1 ]
[ "$(query "$DST" "SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgenabled='O' AND tgname IN ('aranya_protect_row','aranya_protect_truncate') AND tgrelid IN ('public.commercial_review_grant_requests'::regclass,'public.commercial_review_grant_approvals'::regclass,'public.commercial_review_grant_receipts'::regclass)")" = 6 ]
psql -X -q -v ON_ERROR_STOP=1 -U "$BASE" -d "$DST" <<'SQL'
DO $grant_recovery$
DECLARE t text; cmd text;
BEGIN
  FOREACH t IN ARRAY ARRAY['commercial_review_grant_requests','commercial_review_grant_approvals','commercial_review_grant_receipts'] LOOP
    FOREACH cmd IN ARRAY ARRAY['UPDATE public.'||t||' SET '||
        CASE WHEN t='commercial_review_grant_requests' THEN 'id=id' ELSE 'request_id=request_id' END,
        'DELETE FROM public.'||t,'TRUNCATE public.'||t||' CASCADE'] LOOP
      BEGIN
        EXECUTE cmd;
        RAISE EXCEPTION 'Missing grant history protection';
      EXCEPTION WHEN check_violation THEN NULL;
      END;
    END LOOP;
  END LOOP;
  BEGIN
    UPDATE public.commercial_outcome_reviews SET note=note;
    RAISE EXCEPTION 'Missing documentary history protection';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
END $grant_recovery$;
SQL
manifest "$DST" "$TABLES" > "$work/restored.after"
manifest "$SRC" "$TABLES" > "$work/source.after"
manifest "$BASE" "$BASE_TABLES" > "$work/base.after"
cmp -s "$work/restored.before" "$work/restored.after"
cmp -s "$work/source.before" "$work/source.after"
cmp -s "$work/base.before" "$work/base.after"
cleanup
trap - EXIT
[ "$(query "$BASE" "SELECT count(*) FROM pg_database WHERE datname IN ('$SRC','$DST')")" = 0 ]
printf '%s\n' 'Populated grant recovery: 16 nonempty manifests matched; 6 executed decisions, 5 chain links, inactive version 6, historical documentary receipt, 6 restored guards, 10 mutation denials; source unchanged; temporary databases removed.'


# Independent populated canonical history recovery; the prior source is already
# removed. No synthesized link is attached to the legacy documentary receipt.
SRC=aranya_link_recovery_source
DST=aranya_link_recovery_target
[ "$(query "$BASE" "SELECT count(*) FROM pg_database WHERE datname='$SRC'")" = 1 ]
[ "$(query "$BASE" "SELECT count(*) FROM pg_database WHERE datname='$DST'")" = 0 ]
work=$(mktemp -d)
target_created=0
trap cleanup EXIT
LINK=commercial_review_grant_documentary_links

TABLES="$TABLES $LINK"
manifest "$BASE" "$TABLES" > "$work/base.before"
manifest "$SRC" "$TABLES" > "$work/source.before"
pg_dump -U "$BASE" -d "$SRC" --format=custom --no-owner --no-privileges --file="$work/links.dump"
[ -s "$work/links.dump" ]
createdb -U "$BASE" -T template0 "$DST"
target_created=1
pg_restore -U "$BASE" -d "$DST" --exit-on-error --single-transaction --no-owner --no-privileges "$work/links.dump"
manifest "$DST" "$TABLES" > "$work/restored.before"
cmp -s "$work/source.before" "$work/restored.before"
[ "$(query "$DST" 'SELECT version_num FROM public.alembic_version')" = 0033_forest_identity_consent ]
[ "$(query "$DST" "SELECT count(*) FROM public.$LINK")" = 1 ]
[ "$(query "$DST" "SELECT count(*) FROM public.commercial_review_grant_receipts")" = 6 ]
[ "$(query "$DST" "SELECT count(*) FROM public.commercial_outcome_reviews d LEFT JOIN public.$LINK l USING(outcome_id) WHERE l.outcome_id IS NULL")" = 1 ]
[ "$(query "$DST" "SELECT count(*) FROM public.$LINK l JOIN public.commercial_outcome_reviews d ON (l.outcome_id,l.task_id,l.reviewer_id,l.authority_ref)=(d.outcome_id,d.task_id,d.reviewer_id,d.authority_ref) JOIN public.commercial_review_grant_requests q ON (l.request_id,l.grant_action,l.authority_ref)=(q.id,q.action,q.authority_ref) JOIN public.commercial_review_grant_receipts r ON (l.request_id,l.task_id,l.reviewer_id,l.grant_version,l.grant_digest)=(r.request_id,r.task_id,r.reviewer_id,r.after_version,r.after_digest) JOIN public.commercial_review_grant_versions v ON (l.task_id,l.reviewer_id)=(v.task_id,v.reviewer_id) JOIN public.commercial_task_review_grants g ON (l.task_id,l.reviewer_id)=(g.task_id,g.reviewer_id) WHERE l.grant_action='ISSUE' AND l.grant_version=5 AND v.version=6 AND NOT g.active")" = 1 ]
[ "$(query "$DST" "SELECT count(*) FROM pg_constraint WHERE conrelid='public.$LINK'::regclass AND contype='f' AND convalidated")" = 3 ]
[ "$(query "$DST" "SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgenabled='O' AND tgrelid='public.$LINK'::regclass AND tgname IN ('aranya_protect_row','aranya_protect_truncate')")" = 2 ]
psql -X -q -v ON_ERROR_STOP=1 -U "$BASE" -d "$DST" <<'SQL'
DO $link_recovery$
DECLARE cmd text;
BEGIN
  FOREACH cmd IN ARRAY ARRAY[
    'UPDATE public.commercial_review_grant_documentary_links SET grant_version=6',
    'DELETE FROM public.commercial_review_grant_documentary_links',
    'TRUNCATE public.commercial_review_grant_documentary_links'
  ] LOOP
    BEGIN
      EXECUTE cmd;
      RAISE EXCEPTION 'Missing restored linkage protection';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
  END LOOP;
END $link_recovery$;
SQL
manifest "$DST" "$TABLES" > "$work/restored.after"
manifest "$SRC" "$TABLES" > "$work/source.after"
manifest "$BASE" "$TABLES" > "$work/base.after"
cmp -s "$work/restored.before" "$work/restored.after"
cmp -s "$work/source.before" "$work/source.after"
cmp -s "$work/base.before" "$work/base.after"
cleanup
trap - EXIT
[ "$(query "$BASE" "SELECT count(*) FROM pg_database WHERE datname IN ('$SRC','$DST')")" = 0 ]
printf '%s\n' 'Canonical linkage recovery: 17 manifests matched; exact issued version 5 retained after version 6 revocation; one legacy receipt unlinked; 3 validated foreign keys, 2 restored guards and 3 mutation denials; source unchanged; temporary databases removed.'
