import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from backend.demo_context import principal, Principal
from backend.core.config import settings
from backend.db.connection import connection
from backend.db.audit import audit
from backend.integrations.aws import client
from backend.worker.ingest import process_s3_key

class Upload(BaseModel):
    filename: str = Field(min_length=1, max_length=180)


class CompleteUpload(BaseModel):
    document_id: uuid.UUID

router = APIRouter(prefix="/api/documents", tags=["Documents"])

# generates pre-signed url
@router.post("/uploads")
def create_upload(body: Upload, p: Principal = Depends(principal)):
    suffix = Path(body.filename).suffix.lower()

    if suffix not in {".pdf", ".docx", ".txt", ".md"}:
        raise HTTPException(
            400,
            "Allowed types: PDF, DOCX, TXT, MD",
        )

    doc_id = str(uuid.uuid4()) #generates a random UUID
    key = f"tenants/{p.tenant}/incoming/{doc_id}/v1{suffix}"

    with connection() as conn:
        conn.execute(
            """
            INSERT INTO documents(
                id, tenant_id, title, owner_sub,
                allowed_groups, s3_key, status, current_version
            )
            VALUES (%s, %s, %s, %s, %s, %s, 'pending', 1)
            """,
            (
                doc_id,
                p.tenant,
                body.filename,
                p.subject,
                ["workspace"],
                key,
            ),
        )

        audit(
            conn,
            p.subject,
            p.tenant,
            "upload_requested",
            {"document_id": doc_id},
        )

    url = client("s3").generate_presigned_url(
        "put_object",
        Params={
            "Bucket": settings().s3_bucket,
            "Key": key,
            "ContentType": "application/octet-stream",
        },
        ExpiresIn=300,
    )

    return {
        "document_id": doc_id,
        "upload_url": url,
        "headers": {
            "Content-Type": "application/octet-stream",
        },
    }

# - tenant_id: Identifies which tenant owns the document.
# - owner_sub: Identifies the user who uploaded it.
# - allowed_groups: Controls which groups can access it.


# Document ingestion
@router.post("/complete")
def complete_upload(
    body: CompleteUpload,
    p: Principal = Depends(principal),
):
    with connection() as conn:
        row = conn.execute(
            """
            SELECT s3_key, status
            FROM documents
            WHERE id = %s AND tenant_id = %s
            """,
            (body.document_id, p.tenant),
        ).fetchone()

    if not row:
        raise HTTPException(404, "Document not found")

    if row["status"] == "ready":
        return {"status": "ready"}

    if row["status"] == "processing": 
        raise HTTPException(409, "Already processing")
        # parsing and chunking started

    try:
        process_s3_key(row["s3_key"])

    except Exception as exc:
        raise HTTPException(
            502,
            "Ingestion failed. Check server logs and document status.",
        ) from exc

    return {"status": "ready"}

# Fetches list of all documents that the user has access to, either by being the owner or by being in an allowed group.
@router.get("")
def documents(p: Principal = Depends(principal)):
    with connection() as conn:
        rows = conn.execute(
            """
            SELECT id, title, status, current_version,
                   created_at, allowed_groups
            FROM documents
            WHERE tenant_id = %s
              AND (allowed_groups && %s::text[] OR owner_sub = %s)
            ORDER BY created_at DESC
            LIMIT 100
            """,
            (p.tenant, list(p.groups), p.subject),
        ).fetchall()

    return {"documents": rows}