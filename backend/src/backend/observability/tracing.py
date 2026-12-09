"""Privacy-first tracing decorators."""

import logging

log = logging.getLogger(__name__)

def trace(name):
    """Trace function execution without capturing inputs or outputs."""

    def decorate(fn):
        try:
            import rius

            return rius.observe(
                name=name,
                capture_input=False,
                capture_output=False
            )(fn)

        except ImportError:
            log.warning("Rius not installed. Tracing disabled for %s", name)
            return fn

    return decorate