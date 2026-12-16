"""Identifiers for paper-only public filing strategies."""

PULLBACK = "insider_pullback"
RECOVERY = "insider_distress_recovery"
NAMES = {PULLBACK: "Insider Pullback", RECOVERY: "Insider Distress Recovery"}
POOL = (RECOVERY, "mean_reversion", PULLBACK)
