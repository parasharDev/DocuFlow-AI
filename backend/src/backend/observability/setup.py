"""Initialize Rius observability."""
import logging
import os

log = logging.getLogger(__name__)


def initialize():
    """Initialize observability once during application startup."""

    if (
        not os.getenv("RIUS_API_KEY")
        or os.getenv("RIUS_DISABLED", "false").lower()
        in ("1", "true", "yes")
    ):
        log.info("Rius observability disabled")
        return

    try:
        import rius

        rius.init(
            service_name=os.getenv(
                "RIUS_SERVICE_NAME",
                "docuflow-ai"
            ),
            capture_content=False
        )

        log.info("Rius observability enabled")

    except Exception:
        log.exception(
            "Rius initialization failed; application will continue "
            "without telemetry"
        )