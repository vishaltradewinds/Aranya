from __future__ import annotations
import hashlib
import logging
import os
import boto3
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import APIRouter, File, HTTPException, UploadFile, Query
from pydantic import BaseModel, ConfigDict, Field
from .auth import Principal
from .commercial_identity import require_active_permission
from .db import SessionLocal, EvidenceObjectRecord, EvidenceRecord
from .commercial_lot_authority import scoped_lot

router=APIRouter(prefix="/api/v1/evidence-objects",tags=["evidence-objects"])
logger=logging.getLogger(__name__)
class EvidenceObjectResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    entity_id: str
    evidence_type: str
    object_uri: str
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    mime_type: str | None
    size_bytes: int | None
    captured_by: str | None = None
    captured_at: datetime | None = None
    storage_status: str


MAX_BYTES=10*1024*1024
S3_BUCKET=os.getenv("ARANYA_EVIDENCE_BUCKET")
S3_ENDPOINT=os.getenv("ARANYA_EVIDENCE_ENDPOINT")
S3_REGION=os.getenv("ARANYA_EVIDENCE_REGION","auto")
S3_ACCESS_KEY=os.getenv("ARANYA_EVIDENCE_ACCESS_KEY")
S3_SECRET_KEY=os.getenv("ARANYA_EVIDENCE_SECRET_KEY")

def store_object(key:str,data:bytes,content_type:str|None,digest:str,object_id:str):
    if not S3_BUCKET or not S3_ACCESS_KEY or not S3_SECRET_KEY:
        raise HTTPException(503,"Durable evidence storage is not configured")
    client=boto3.client("s3",region_name=S3_REGION,endpoint_url=S3_ENDPOINT or None,aws_access_key_id=S3_ACCESS_KEY,aws_secret_access_key=S3_SECRET_KEY)
    client.put_object(
        Bucket=S3_BUCKET,
        Key=key,
        Body=data,
        ContentType=content_type or "application/octet-stream",
        Metadata={"sha256":digest,"evidence-object-id":object_id},
    )
    return f"s3://{S3_BUCKET}/{key}"

@router.post("",status_code=201,response_model=EvidenceObjectResponse)
async def upload_evidence(entity_id:str,evidence_type:str,file:UploadFile=File(...),principal:Principal=require_active_permission("evidence:create")):
    with SessionLocal() as db:
        scoped_lot(db,entity_id,principal,write=True)
        if not S3_BUCKET or not S3_ACCESS_KEY or not S3_SECRET_KEY:
            raise HTTPException(503,"Durable evidence storage is not configured")
        data=await file.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES: raise HTTPException(413,"Evidence object exceeds 10MB limit")
        digest=hashlib.sha256(data).hexdigest()
        object_id=f"AREO-{uuid4().hex[:12].upper()}"
        now=datetime.now(timezone.utc)
        key=f"{entity_id}/{object_id}"
        obj=EvidenceObjectRecord(
            id=object_id,
            entity_id=entity_id,
            evidence_type=evidence_type,
            object_uri=f"s3://{S3_BUCKET}/{key}",
            content_hash=digest,
            mime_type=file.content_type,
            size_bytes=len(data),
            captured_by=principal.user_id,
            captured_at=now,
            storage_status="STORAGE_PENDING",
        )
        db.add(obj)
        db.commit()
        try:
            object_uri=store_object(key,data,file.content_type,digest,object_id)
        except Exception as exc:
            logger.warning("Evidence object storage failed for %s (%s)",object_id,type(exc).__name__)
            try:
                obj.storage_status="STORAGE_FAILED"
                db.commit()
            except Exception:
                db.rollback()
                logger.exception("Evidence object failure status could not be persisted for %s",object_id)
            raise HTTPException(503,"Evidence object storage failed; object is not accepted") from None
        obj.object_uri=object_uri
        obj.storage_status="STORED"
        try:
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Evidence object stored but metadata finalization is pending for %s",object_id)
            raise HTTPException(503,"Evidence object stored but metadata finalization is pending") from None
        return {
            "id":object_id,
            "entity_id":entity_id,
            "evidence_type":evidence_type,
            "object_uri":object_uri,
            "content_hash":digest,
            "mime_type":file.content_type,
            "size_bytes":len(data),
            "storage_status":"STORED",
        }

@router.get("/{object_id}",response_model=EvidenceObjectResponse)
def get_evidence_object(object_id:str,principal:Principal=require_active_permission("lot:read")):
    with SessionLocal() as db:
        o=db.get(EvidenceObjectRecord,object_id)
        if not o: raise HTTPException(404,"Evidence object not found")
        scoped_lot(db,o.entity_id,principal)
        if o.storage_status=="STORAGE_PENDING":
            raise HTTPException(409,"Evidence object storage is still pending")
        if o.storage_status!="STORED":
            raise HTTPException(410,"Evidence object is not available")
        return {"id":o.id,"entity_id":o.entity_id,"evidence_type":o.evidence_type,"object_uri":o.object_uri,"content_hash":o.content_hash,"mime_type":o.mime_type,"size_bytes":o.size_bytes,"captured_by":o.captured_by,"captured_at":o.captured_at,"storage_status":o.storage_status}
