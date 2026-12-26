from fastapi import APIRouter, Depends, HTTPException

from backend.demo_context import principal, Principal
from backend.db.connection import connection

router = APIRouter(prefix="/api/admin", tags=["Admin"])

# Returns document processing statistics and user feedback summaries for the current tenant.
@router.get("/metrics")
def metrics(p: Principal = Depends(principal)):
    with connection() as conn:
        docs = conn.execute(
            """
            SELECT status, count(*) AS total
            FROM documents
            WHERE tenant_id = %s
            GROUP BY status
            """,
            (p.tenant,),
        ).fetchall()

        fb = conn.execute(
            """
            SELECT rating, count(*) AS total
            FROM feedback
            WHERE tenant_id = %s
            GROUP BY rating
            """,
            (p.tenant,),
        ).fetchall()

    return {
        "documents": docs,
        "feedback": fb,
    }

# Returns aggregated input and output guardrail blocking statistics for the admin dashboard.
@router.get("/guardrails")
def guardrail_metrics(p: Principal = Depends(principal)):
    if not p.admin:
        raise HTTPException(403, "Admin only")

    with connection() as conn:
        rows = conn.execute(
            """
            SELECT action, count(*) AS total
            FROM audit_events
            WHERE tenant_id = %s
              AND action IN (
                  'guardrail_input_blocked',
                  'guardrail_output_blocked'
              )
            GROUP BY action
            ORDER BY action
            """,
            (p.tenant,),
        ).fetchall()

    return {
        "events": rows,
        "mode": "deterministic_demo",
        "managed_bedrock_guardrails": False,
    }