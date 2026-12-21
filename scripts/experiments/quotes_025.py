"""Download scheduled-event SIP data into a separate cache using the 024 read-only client."""

import quotes_024 as tape

OUT = tape.OUT.parent / "ql-cycle-025"
CACHE = OUT / "quotes"
SIGNALS = "4012481953cbbc95a979c550e1d019e4110faab62c866c5400d2ed2b37b560f2"


if __name__ == "__main__":
    tape.events.ref.weekly.check(OUT / "signals.csv", SIGNALS)
    tape.OUT, tape.CACHE = OUT, CACHE
    tape.run()
