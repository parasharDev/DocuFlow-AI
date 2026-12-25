from fastapi import APIRouter, Depends
from backend.demo_context import principal, Principal
from backend.db.connection import connection
from pydantic import BaseModel, Field

class Feedback(BaseModel):
    document_id: str | None = None
    rating: int = Field(ge=-1, le=1)
    note: str = Field(default="", max_length=500)

router = APIRouter(prefix="/api", tags=["Feedback"])


@router.post("/feedback")
def feedback(
    body: Feedback,
    p: Principal = Depends(principal),
):
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO feedback(
                tenant_id, actor, rating, note
            )
            VALUES (%s, %s, %s, %s)
            """,
            (p.tenant, p.subject, body.rating, body.note),
        )

    return {"saved": True}