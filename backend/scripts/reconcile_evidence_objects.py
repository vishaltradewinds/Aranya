#!/usr/bin/env python3
"""Operator-invoked evidence object reconciliation.

Default behavior is read-only. --apply only promotes a STORAGE_PENDING database
record to STORED after S3 HEAD metadata proves the exact object id and SHA-256.
This utility never deletes objects, marks records failed, creates records, or
runs as a background/scheduled worker.
"""
from __future__ import annotations

import argparse
import os
from urllib.parse import urlsplit

import boto3
from sqlalchemy import select

from app.db import EvidenceObjectRecord, SessionLocal


def storage_client():
    bucket = os.getenv("ARANYA_EVIDENCE_BUCKET")
    access = os.getenv("ARANYA_EVIDENCE_ACCESS_KEY")
    secret = os.getenv("ARANYA_EVIDENCE_SECRET_KEY")
    if not bucket or not access or not secret:
        raise RuntimeError("Durable evidence storage credentials are not configured")
    return bucket, boto3.client(
        "s3",
        region_name=os.getenv("ARANYA_EVIDENCE_REGION", "auto"),
        endpoint_url=os.getenv("ARANYA_EVIDENCE_ENDPOINT") or None,
        aws_access_key_id=access,
        aws_secret_access_key=secret,
    )


def object_key(record: EvidenceObjectRecord, bucket: str) -> str:
    parsed = urlsplit(record.object_uri)
    if parsed.scheme != "s3" or parsed.netloc != bucket:
        raise ValueError("Stored URI does not identify the configured evidence bucket")
    key = parsed.path.lstrip("/")
    if key != f"{record.entity_id}/{record.id}":
        raise ValueError("Stored object key does not match the canonical entity/object binding")
    return key


def reconcile(*, limit: int, apply: bool) -> int:
    bucket, client = storage_client()
    checked = 0
    with SessionLocal() as db:
        if apply and db.bind.dialect.name != "postgresql":
            raise RuntimeError("--apply requires PostgreSQL row-lock semantics; use dry-run only on other dialects")
        records = db.execute(
            select(EvidenceObjectRecord)
            .where(EvidenceObjectRecord.storage_status == "STORAGE_PENDING")
            .order_by(EvidenceObjectRecord.captured_at, EvidenceObjectRecord.id)
            .limit(limit)
        ).scalars().all()
        for record in records:
            checked += 1
            try:
                key = object_key(record, bucket)
                head = client.head_object(Bucket=bucket, Key=key)
                metadata = {str(k).lower(): str(v) for k, v in (head.get("Metadata") or {}).items()}
                matches = (
                    metadata.get("sha256") == record.content_hash
                    and metadata.get("evidence-object-id") == record.id
                    and int(head.get("ContentLength", -1)) == int(record.size_bytes or -2)
                )
                if not matches:
                    print(f"UNRESOLVED {record.id}: object metadata or size mismatch")
                    continue
                print(f"{'WOULD_PROMOTE' if not apply else 'PROMOTED'} {record.id}: object identity, digest and size match")
                if apply:
                    locked = db.execute(
                        select(EvidenceObjectRecord)
                        .where(
                            EvidenceObjectRecord.id == record.id,
                            EvidenceObjectRecord.storage_status == "STORAGE_PENDING",
                        )
                        .with_for_update()
                    ).scalar_one_or_none()
                    if locked is None:
                        print(f"SKIPPED {record.id}: state changed during reconciliation")
                        continue
                    locked.storage_status = "STORED"
                    db.commit()
            except Exception as exc:
                if apply:
                    db.rollback()
                print(f"UNRESOLVED {record.id}: {type(exc).__name__}")
    print(f"checked={checked} mode={'apply' if apply else 'dry-run'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--apply", action="store_true", help="promote only records with exact S3 metadata/digest/size match")
    args = parser.parse_args()
    if args.limit < 1 or args.limit > 1000:
        parser.error("--limit must be between 1 and 1000")
    return reconcile(limit=args.limit, apply=args.apply)


if __name__ == "__main__":
    raise SystemExit(main())
