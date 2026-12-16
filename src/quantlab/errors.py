"""Messages safe to expose through dashboard responses and job status."""

import logging


class PublicError(ValueError):
    """Deliberately user-facing validation message without paths or credentials."""


def public_error(error):
    if isinstance(error, PublicError):
        return str(error)[:400]
    if isinstance(error, (ValueError, KeyError, TypeError)):
        return "Invalid input. Check the selected data and settings."
    # Keep exception text, URLs, request bodies and file paths out of both channels.
    trace = error.__traceback__
    if trace:
        while trace.tb_next:
            trace = trace.tb_next
        logging.getLogger(__name__).error(
            "%s in %s at line %d", type(error).__name__, trace.tb_frame.f_code.co_name, trace.tb_lineno
        )
    return "Operation failed. Check the QuantLab server console."
