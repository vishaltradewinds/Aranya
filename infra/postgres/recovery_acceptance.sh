#!/bin/sh
# Disposable PostgreSQL lab only. No production backup or external storage.
set -eu
umask 077
SRC=aranya_lab
DST=aranya_recovery_probe
export PGOPTIONS='-c timezone=UTC'
[ "${POSTGRES_DB:-}" = "$SRC" ] && [ "${POSTGRES_USER:-}" = "$SRC" ] || exit 1
query() {
    psql -X -qAt -v ON_ERROR_STOP=1 -U "$SRC" -d "$1" -c "$2"
}
[ "$(query "$SRC" "SELECT current_database()||':'||current_user||':'||session_user")" = "$SRC:$SRC:$SRC" ]
[ "$(query "$SRC" "SELECT current_setting('server_version_num')::int BETWEEN 160000 AND 169999")" = t ]
[ "$(query "$SRC" "SELECT count(*) FROM pg_database WHERE datname='$DST'")" = 0 ]
[ "$(query "$SRC" 'SELECT count(*) FROM public.organizations')" = 1 ]
[ "$(query "$SRC" 'SELECT count(*) FROM public.virtual_signed_events')" = 6 ]
[ "$(query "$SRC" 'SELECT count(*) FROM public.forest_deployment_dossiers')" = 0 ]
[ "$(query "$SRC" 'SELECT version_num FROM public.alembic_version')" = 0033_forest_identity_consent ]
work=$(mktemp -d)
created=0
cleanup() {
    if [ "$created" = 1 ]; then
        dropdb -U "$SRC" "$DST" || { rm -rf "$work"; return 1; }
    fi
    rm -rf "$work"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
TABLES='alembic_version organizations users commercial_lot_scope commercial_lot_review_grants commercial_journey_scope commercial_handover_scope commercial_task_evidence commercial_task_review_grants commercial_outcome_reviews commercial_outcome_manifests commercial_handover_packets commercial_handover_acknowledgements commercial_identity_epochs commercial_identity_authorities commercial_identity_requests commercial_identity_approvals commercial_identity_execution_receipts commercial_identity_bindings commercial_identity_enrollment_proofs commercial_review_grant_authorities commercial_review_grant_requests commercial_review_grant_approvals commercial_review_grant_receipts commercial_review_grant_versions forest_units forest_context_grants forest_observation_grants wildfire_observations virtual_device_keys virtual_signed_events forest_review_grants wildfire_review_decisions forest_dossier_grants forest_deployment_dossiers forest_dossier_review_grants forest_dossier_reviews forest_asu_sets forest_asu_set_grants forest_device_admin_grants virtual_device_provision_records forest_spatial_grants forest_synthetic_envelopes forest_synthetic_set_points forest_fsi_grants forest_satellite_fixtures forest_advisory_runs forest_advisory_task_events forest_gateway_grants forest_gateway_keys forest_gateway_diagnostic_receipts forest_gateway_read_grants forest_incident_grants wildfire_synthetic_incidents forest_response_grants wildfire_synthetic_responses wildfire_synthetic_executions forest_closure_grants wildfire_synthetic_closures forest_recovery_grants wildfire_synthetic_recovery forest_identity_authorities forest_identity_requests forest_identity_approvals forest_identity_receipts forest_identity_bindings forest_identity_proofs forest_identity_epochs forest_identity_consents'
manifest() {
    database=$1
    for table in $TABLES; do
        printf '%s:' "$table"
        query "$database" "SELECT count(*)::text || ':' || encode(sha256(convert_to(coalesce(string_agg(to_jsonb(t)::text,chr(10) ORDER BY to_jsonb(t)::text COLLATE \"C\"),''),'UTF8')),'hex') FROM public.$table t"
    done
}
manifest "$SRC" > "$work/source.before"
pg_dump -U "$SRC" -d "$SRC" --format=custom --no-owner --no-privileges --file="$work/lab.dump"
[ -s "$work/lab.dump" ]
createdb -U "$SRC" -T template0 "$DST"
created=1
pg_restore -U "$SRC" -d "$DST" --exit-on-error --single-transaction --no-owner --no-privileges "$work/lab.dump"
manifest "$DST" > "$work/restored"
cmp -s "$work/source.before" "$work/restored"
[ "$(query "$DST" "SELECT ST_Covers(ST_MakeEnvelope(0,0,100,100,0),ST_SetSRID(ST_MakePoint(25,60),0))")" = t ]
[ "$(query "$DST" "SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgenabled='O' AND tgname IN ('aranya_protect_row','aranya_protect_truncate') AND tgrelid IN ('public.wildfire_observations'::regclass,'public.wildfire_review_decisions'::regclass,'public.forest_dossier_reviews'::regclass,'public.virtual_signed_events'::regclass,'public.forest_deployment_dossiers'::regclass,'public.virtual_device_keys'::regclass,'public.forest_satellite_fixtures'::regclass,'public.forest_advisory_runs'::regclass,'public.forest_advisory_task_events'::regclass,'public.forest_gateway_keys'::regclass,'public.forest_gateway_diagnostic_receipts'::regclass,'public.wildfire_synthetic_incidents'::regclass,'public.wildfire_synthetic_responses'::regclass,'public.wildfire_synthetic_executions'::regclass,'public.wildfire_synthetic_closures'::regclass,'public.wildfire_synthetic_recovery'::regclass,'public.commercial_lot_scope'::regclass,'public.commercial_journey_scope'::regclass,'public.commercial_handover_scope'::regclass,'public.commercial_task_evidence'::regclass,'public.commercial_outcome_reviews'::regclass,'public.commercial_outcome_manifests'::regclass,'public.commercial_handover_packets'::regclass,'public.commercial_handover_acknowledgements'::regclass,'public.commercial_identity_requests'::regclass,'public.commercial_identity_approvals'::regclass,'public.commercial_identity_execution_receipts'::regclass,'public.commercial_identity_bindings'::regclass,'public.commercial_review_grant_requests'::regclass,'public.commercial_review_grant_approvals'::regclass,'public.commercial_review_grant_receipts'::regclass,'public.forest_identity_requests'::regclass,'public.forest_identity_approvals'::regclass,'public.forest_identity_receipts'::regclass,'public.forest_identity_bindings'::regclass,'public.forest_identity_consents'::regclass)")" = 72 ]
query "$DST" 'DO $$ BEGIN UPDATE public.virtual_signed_events SET payload_hex=payload_hex; RAISE EXCEPTION '\''Missing update protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
query "$DST" 'DO $$ BEGIN TRUNCATE public.virtual_signed_events; RAISE EXCEPTION '\''Missing truncate protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
[ "$(query "$DST" 'SELECT count(*) FROM public.forest_advisory_task_events')" = 10 ]
[ "$(query "$DST" "SELECT count(*) FROM public.forest_advisory_task_events t JOIN public.forest_advisory_runs r USING (organization_id,unit_id,set_id,actor_id,run,algorithm,source_sha256,report_sha256) WHERE t.state='COMPLETED'")" = 1 ]
query "$DST" 'DO $$ BEGIN UPDATE public.forest_advisory_task_events SET state=state; RAISE EXCEPTION '\''Missing task update protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
query "$DST" 'DO $$ BEGIN TRUNCATE public.forest_advisory_task_events; RAISE EXCEPTION '\''Missing task truncate protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
[ "$(query "$DST" "SELECT count(*) FROM public.wildfire_synthetic_incidents i JOIN public.wildfire_observations o ON (i.observation_id,i.organization_id,i.unit_id,i.source_digest,i.submitted_by)=(o.id,o.organization_id,o.unit_id,o.payload_sha256,o.submitted_by) JOIN public.wildfire_review_decisions d ON (i.observation_id,i.source_digest,i.reviewed_by,i.review_decision)=(d.observation_id,d.source_digest,d.reviewed_by,d.decision) WHERE i.simulated AND i.opened_by<>i.reviewed_by AND i.opened_by<>i.submitted_by AND i.reviewed_by<>i.submitted_by")" = 1 ]
query "$DST" 'DO $$ BEGIN UPDATE public.wildfire_synthetic_incidents SET reason=reason; RAISE EXCEPTION '\''Missing incident update protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
query "$DST" 'DO $$ BEGIN TRUNCATE public.wildfire_synthetic_incidents,public.wildfire_synthetic_responses,public.wildfire_synthetic_executions,public.wildfire_synthetic_closures,public.wildfire_synthetic_recovery; RAISE EXCEPTION '\''Missing incident truncate protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
[ "$(query "$DST" "SELECT count(*) FROM public.wildfire_synthetic_responses r JOIN public.wildfire_synthetic_incidents i USING (observation_id,organization_id,unit_id,source_digest) WHERE r.assigned_by<>r.assigned_to AND r.simulated")" = 1 ]
query "$DST" 'DO $$ BEGIN UPDATE public.wildfire_synthetic_responses SET reason=reason; RAISE EXCEPTION '\''Missing response update protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
query "$DST" 'DO $$ BEGIN TRUNCATE public.wildfire_synthetic_responses,public.wildfire_synthetic_executions,public.wildfire_synthetic_closures,public.wildfire_synthetic_recovery; RAISE EXCEPTION '\''Missing response truncate protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
[ "$(query "$DST" "SELECT count(*) FROM public.wildfire_synthetic_executions e JOIN public.wildfire_synthetic_responses r USING (observation_id,organization_id,unit_id,source_digest) WHERE e.executed_by=r.assigned_to AND e.simulated AND length(e.execution_digest)=64")" = 1 ]
query "$DST" 'DO $$ BEGIN UPDATE public.wildfire_synthetic_executions SET note=note; RAISE EXCEPTION '\''Missing execution update protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
query "$DST" 'DO $$ BEGIN TRUNCATE public.wildfire_synthetic_executions,public.wildfire_synthetic_closures,public.wildfire_synthetic_recovery; RAISE EXCEPTION '\''Missing execution truncate protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
[ "$(query "$DST" "SELECT count(*) FROM public.wildfire_synthetic_closures cl JOIN public.wildfire_synthetic_executions e USING (observation_id,organization_id,unit_id,source_digest,execution_digest,executed_by,outcome) WHERE cl.closed_by<>cl.executed_by AND cl.closed_by<>cl.assigned_by AND cl.closed_by<>cl.opened_by AND cl.simulated AND e.outcome='EXERCISE_COMPLETED'")" = 1 ]
query "$DST" 'DO $$ BEGIN UPDATE public.wildfire_synthetic_closures SET reason=reason; RAISE EXCEPTION '\''Missing closure update protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
query "$DST" 'DO $$ BEGIN TRUNCATE public.wildfire_synthetic_closures,public.wildfire_synthetic_recovery; RAISE EXCEPTION '\''Missing closure truncate protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
[ "$(query "$DST" "SELECT count(*) FROM public.wildfire_synthetic_recovery a JOIN public.wildfire_synthetic_closures cl USING (observation_id,organization_id,unit_id,source_digest,execution_digest,closed_by) WHERE a.assessed_by<>a.closed_by AND a.simulated AND length(a.assessment_digest)=64")" = 1 ]
query "$DST" 'DO $$ BEGIN UPDATE public.wildfire_synthetic_recovery SET note=note; RAISE EXCEPTION '\''Missing recovery update protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
query "$DST" 'DO $$ BEGIN TRUNCATE public.wildfire_synthetic_recovery; RAISE EXCEPTION '\''Missing recovery truncate protection'\''; EXCEPTION WHEN check_violation THEN NULL; END $$' >/dev/null
manifest "$DST" > "$work/restored.after"
manifest "$SRC" > "$work/source.after"
cmp -s "$work/source.before" "$work/restored.after"
cmp -s "$work/source.before" "$work/source.after"
cleanup
created=0
trap - EXIT
[ "$(query "$SRC" "SELECT count(*) FROM pg_database WHERE datname='$DST'")" = 0 ]
printf '%s\n' 'Native backup/restore acceptance: 69 scoped table manifests matched; PostGIS and 72 triggers restored; update/truncate blocked; source unchanged; temporary database removed.'
