import uuid
from fastapi import APIRouter, Depends, HTTPException
from backend.demo_context import principal, Principal
from backend.db.connection import connection
from backend.db.audit import audit
from pydantic import BaseModel


class ApprovalDecision(BaseModel):
    approve: bool


router = APIRouter(prefix="/api/approvals", tags=["Approvals"])

# Retrieves the list of approvals for the current tenant. Only accessible by admins.
@router.get("")
def list_approvals(p: Principal = Depends(principal)):
    if not p.admin:
        raise HTTPException(403, "Admin only")

    with connection() as conn:
        rows = conn.execute(
            """
            SELECT id, requester, question, status,
                   reviewer, created_at, reviewed_at
            FROM approvals
            WHERE tenant_id = %s
            ORDER BY created_at DESC
            LIMIT 100
            """,
            (p.tenant,),
        ).fetchall()

    return {"approvals": rows}


@router.post("/{approval_id}/decision")
def decide(
    approval_id: uuid.UUID,
    body: ApprovalDecision,
    p: Principal = Depends(principal),
):
    if not p.admin:
        raise HTTPException(403, "Admin only")

    status = "approved" if body.approve else "rejected"

    with connection() as conn:
        row = conn.execute(
            """
            UPDATE approvals
            SET status = %s,
                reviewer = %s,
                reviewed_at = now()
            WHERE id = %s
              AND tenant_id = %s
              AND status = 'pending'
            RETURNING id
            """,
            (status, p.subject, approval_id, p.tenant),
        ).fetchone()

        if not row:
            raise HTTPException(404, "Pending approval not found")

        audit(
            conn,
            p.subject,
            p.tenant,
            "approval_decided",
            {
                "id": str(approval_id),
                "approved": body.approve,
            },
        )

    # Approval records a decision; it does not execute the requested action.
    return {
        "status": status,
        "executed": False,
    }