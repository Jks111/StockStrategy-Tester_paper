"""Local worker permission, independent of portable credentials and the trading ledger."""

import socket

from .errors import PublicError
from .storage import ROOT

MODE_FILE = ROOT / ".quantlab-mode"
DISABLED = "Development mode — trading disabled. Use the dedicated laptop for paper trading."


def paper_enabled():
    """Only an explicit, host-bound setting can authorize the paper worker."""
    try:
        host = socket.gethostname().strip().casefold()
        setting = MODE_FILE.read_text(encoding="utf-8-sig").strip().casefold()
    except (OSError, UnicodeError):
        return False
    return bool(host) and setting == f"paper:{host}"


def require_paper():
    if not paper_enabled():
        raise PublicError(DISABLED)
