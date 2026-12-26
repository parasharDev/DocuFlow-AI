from fastapi import APIRouter, HTTPException
from backend.db.connection import connection

router = APIRouter(tags=["Health"])


@router.get("/health/live")
def live():
    return {"status": "alive"}


@router.get("/health/ready")
def ready():
    try:
        with connection() as conn:
            conn.execute("SELECT 1").fetchone()
            # fetchone() retrieves the first row from the query result.

        return {"status": "ready"}

    except Exception as exc:
        print(f"Database connection failed: {repr(exc)}")
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc