import uuid
from fastapi import APIRouter, Depends, HTTPException
from backend.demo_context import principal, Principal
from backend.core.config import settings
from backend.db.connection import connection
from backend.db.audit import audit
from backend.db.memory import history, save_turn, list_messages
from backend.rag.workflow import chat as rag_chat
from backend.guardrails.checks import classify_input
from pydantic import BaseModel, Field

class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    conversation_id: uuid.UUID | None = None

router = APIRouter(prefix="/api", tags=["Chat"])


@router.post("/chat")
def ask(body: Ask, p: Principal = Depends(principal)):
    reason = classify_input(body.question)

    if reason:
        with connection() as conn:
            audit(
                conn,
                p.subject,
                p.tenant,
                "guardrail_input_blocked",
                {"reason": reason},
            )

        raise HTTPException(
            400,
            f"Input guardrail blocked this request ({reason}).",
        )

    if settings().hitl_enabled and any(
        x in body.question.lower()
        for x in ("delete", "export", "send to", "update policy")
    ):
        with connection() as conn:
            row = conn.execute(
                """
                INSERT INTO approvals(
                    tenant_id, requester, question, status
                )
                VALUES (%s, %s, %s, %s)
                RETURNING id
                """,
                (p.tenant, p.subject, body.question, "pending"),
            ).fetchone()

            audit(
                conn,
                p.subject,
                p.tenant,
                "approval_requested",
                {"id": str(row["id"])},
            )

        return {
            "answer": (
                "This request requires administrator approval "
                "before any action. Open the Approvals tab to review it."
            ),
            "sources": [],
            "status": "pending_approval",
            "approval_id": str(row["id"]),
        }

    conversation_id = body.conversation_id or uuid.uuid4()

    prior = history(p.tenant, conversation_id)

    result = rag_chat(p, body.question, prior)

    save_turn(
        p.tenant,
        conversation_id,
        body.question,
        result["answer"],
    )

    if result.get("answer") == (
        "The response was blocked by the sensitive-data output guardrail."
    ):
        with connection() as conn:
            audit(
                conn,
                p.subject,
                p.tenant,
                "guardrail_output_blocked",
                {"conversation_id": str(conversation_id)},
            )

        result["status"] = "guardrail_blocked"
        result["sources"] = []

    return {
        **result,
        "conversation_id": str(conversation_id),
    }


@router.get("/conversations/{conversation_id}/messages")
def conversation_messages(
    conversation_id: uuid.UUID,
    p: Principal = Depends(principal),
):
    return {
        "conversation_id": str(conversation_id),
        "messages": list_messages(p.tenant, conversation_id),
    }