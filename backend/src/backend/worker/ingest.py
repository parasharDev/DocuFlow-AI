
import io
import logging
from pathlib import Path

from docx import Document
from pypdf import PdfReader

from backend.core.config import settings
from backend.db.connection import connection
from backend.db.audit import audit
from backend.integrations.aws import client
from backend.integrations.llm.embeddings import embed
from backend.rag.vectorstore import upsert
from backend.observability.tracing import trace


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

log = logging.getLogger("docuflow.worker")


def parse_document(blob: bytes, suffix: str):
    """
    Extract text from supported document formats.

    Returns:
        List of tuples containing (page_number, extracted_text).
    """

    if suffix == ".pdf":
        reader = PdfReader(io.BytesIO(blob)) #PdfReader expects a file-like object or a file path.

        return [
            (i + 1, page.extract_text() or "")
            for i, page in enumerate(reader.pages)
        ]

    # [(1, "Introduction to AI"), (2, "Introduction to RAG")]

    if suffix == ".docx":
        document = Document(io.BytesIO(blob))

        text = "\n".join(
            paragraph.text for paragraph in document.paragraphs
        )

        return [(1, text)]

        # 1because: this implementation treats the entire DOCX document as one unit rather than tracking individual pages. 
        # DOCX page boundaries aren't reliably available through python-docx.

    if suffix == ".txt":
        return [(1, blob.decode("utf-8"))]

    raise ValueError(f"Unsupported file format: {suffix}")



def chunk_text(text: str, size: int = 1200, overlap: int = 180):
    """
    Split extracted text into smaller overlapping chunks.
    """

    if overlap >= size:
        raise ValueError("Overlap must be smaller than chunk size")

    text = " ".join(text.split())

    position = 0

    while position < len(text):
        yield text[position:position + size]
        # yield is used as we want to generate values gradually instead of storing all results in memory at once.

        if position + size >= len(text):
            break

        position += size - overlap




@trace("process_s3_key")
def process_s3_key(key: str):
    """
    Process an uploaded S3 document:

    1. Fetch document metadata from PostgreSQL.
    2. Download the document from S3.
    3. Extract text and create chunks.
    4. Generate embeddings.
    5. Store vectors in Pinecone.
    6. Update document status and audit log.
    """

    s = settings()

    # Step 1: Claim the document for processing.
    with connection() as conn:
        doc = conn.execute(
            """
            SELECT *
            FROM documents
            WHERE s3_key = %s
            FOR UPDATE
            """,
            (key,),
        ).fetchone()

        if not doc:
            log.warning("No document found for S3 key: %s", key)
            return

        if doc["status"] == "ready":
            log.info("Document already processed: %s", doc["id"])
            return

        if doc["status"] not in ("pending", "failed"):
            log.info(
                "Skipping document %s with status %s",
                doc["id"],
                doc["status"],
            )
            return

        conn.execute(
            """
            UPDATE documents
            SET status = 'processing'
            WHERE id = %s
            """,
            (doc["id"],),
        )

    try:
        # Step 2: Download document from S3.
        s3 = client("s3")

        obj = s3.get_object(
            Bucket=s.s3_bucket,
            Key=key,
        )

        if obj["ContentLength"] > s.max_upload_bytes:
            raise ValueError("Upload too large")

        blob = obj["Body"].read(s.max_upload_bytes + 1)

        if len(blob) > s.max_upload_bytes:
            raise ValueError("Upload too large")

        suffix = Path(key).suffix.lower()

        if suffix == ".pdf" and not blob.startswith(b"%PDF"):
            raise ValueError("Invalid PDF file")

        # Step 3: Extract text and create chunks.
        pages = parse_document(blob, suffix)

        parts = [
            (page_number, chunk)
            for page_number, page_text in pages
            for chunk in chunk_text(page_text)
        ]

        if not parts:
            raise ValueError(
                "No extractable text found. "
                "Scanned PDFs require OCR processing."
            )

        # Step 4: Generate embeddings and prepare vector records.
        vectors = []

        for i, (page_number, chunk) in enumerate(parts):
            vectors.append(
                {
                    "id": f'{doc["id"]}:{doc["current_version"]}:{i}',
                    "values": embed(chunk),
                    "metadata": {
                        "document_id": str(doc["id"]),
                        "title": doc["title"],
                        "page": page_number,
                        "text": chunk,
                        "owner_sub": doc["owner_sub"],
                        "allowed_groups": doc["allowed_groups"],
                    },
                }
            )

        # Step 5: Store vectors in Pinecone.
        # Process in batches to avoid sending very large requests.
        for i in range(0, len(vectors), 50):
            upsert(vectors[i:i + 50])

        # Step 6: Update document status and audit log.
        with connection() as conn:
            conn.execute(
                """
                UPDATE documents
                SET status = 'ready'
                WHERE id = %s
                """,
                (doc["id"],),
            )

            audit(
                conn,
                doc["owner_sub"],
                "ingest_ready",
                {
                    "document_id": str(doc["id"]),
                    "chunks": len(parts),
                },
            )

        log.info(
            "Successfully ingested document %s. Chunks: %d",
            doc["id"],
            len(parts),
        )

    except Exception:
        log.exception("Document ingestion failed for S3 key: %s", key)

        with connection() as conn:
            conn.execute(
                """
                UPDATE documents
                SET status = 'failed'
                WHERE id = %s
                """,
                (doc["id"],),
            )

        raise
