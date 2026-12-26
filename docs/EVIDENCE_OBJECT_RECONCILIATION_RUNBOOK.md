# ARANYA evidence object reconciliation runbook

Status: operator-controlled source capability; not executed or runtime-qualified.

## Purpose

Resolve the narrow failure case where an evidence object was uploaded successfully to the configured S3-compatible store but final database metadata commit failed, leaving its row in `STORAGE_PENDING`.

The tool is `backend/scripts/reconcile_evidence_objects.py`. It is manual and operator-invoked. It is not a worker, scheduler, or background task.

## Safety behavior

- Default mode is read-only dry-run.
- Candidate rows are limited to `STORAGE_PENDING`.
- The S3 key must exactly match `{entity_id}/{object_id}` and the configured bucket.
- S3 HEAD metadata must match both the evidence object ID and recorded SHA-256.
- S3 Content-Length must match the database size.
- In `--apply` mode, the row is re-read under a row lock and promoted only if it remains `STORAGE_PENDING`.
- It never deletes objects, overwrites objects, creates metadata, changes `STORAGE_FAILED` rows, or marks a mismatch as stored.
- Any unresolved/missing/mismatched object is reported for manual review; no automatic remediation is attempted.

## Operator sequence

From the repository's `backend/` directory with the approved database and object-store environment configured:

```bash
python -m scripts.reconcile_evidence_objects --limit 100
```

Review every `WOULD_PROMOTE` and `UNRESOLVED` line. Only after separate operator authorization for the specific environment and records:

```bash
python -m scripts.reconcile_evidence_objects --limit 100 --apply
```

The utility is not run by deployment, startup, CI, or a schedule. Keep evidence logs under the organization's approved operational retention controls. Do not paste secrets or signed object URLs into issue trackers.

## Explicit limitations

- No orphan-object discovery or deletion.
- No retry of uploads and no idempotent upload request key.
- No automatic marking of stale pending rows as failed.
- No retention, legal hold, erasure, or lifecycle policy.
- No multi-object transaction across S3 and PostgreSQL.
- No runtime qualification has been performed; this source utility must be reviewed and validated on a disposable PostgreSQL/S3-compatible test environment before operational use.
- Production authorization remains HOLD.
