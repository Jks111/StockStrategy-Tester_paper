"""Run the local research collectors through the Worker dashboard."""

import subprocess
import sys
from datetime import UTC, datetime, timedelta

from .research_data import rebuild
from .storage import ROOT

COLLECTORS = (
    ("USAspending", "usaspending", "usaspending"),
    ("Contract announcements", "contract_announcements", "contract_announcements"),
    ("SEC filings and company news", "company_evidence", "company_evidence"),
    ("SEC insider transactions", "insider_transactions", "insider_evidence"),
    ("Public evidence and subawards", "public_evidence", "public_evidence"),
    ("Financial and ownership profiles", "company_profiles", "company_profiles/expanded"),
    ("Federal Reserve and GDELT news", "market_news", "market_news"),
)


def refresh_research(root, progress):
    today = datetime.now(UTC).date()
    options = {
        "usaspending": ["--start", str(today - timedelta(days=6)), "--end", str(today)],
        "public_evidence": ["--usaspending", str(root / "usaspending")],
    }
    results = []
    for index, (label, script, directory) in enumerate(COLLECTORS, 1):
        command = [
            sys.executable, str(ROOT / "scripts" / f"collect_{script}.py"),
            "--output-dir", str(root / directory), *options.get(script, []),
        ]
        try:
            run = subprocess.run(command, cwd=ROOT, timeout=600, check=False)
            status = "Complete" if run.returncode == 0 else f"Needs attention (exit {run.returncode})"
        except subprocess.TimeoutExpired:
            status = "Timed out"
        except OSError:
            status = "Could not start"
        results.append({"source": label, "status": status})
        progress(index)
    results.extend(clean_saved_research(root, lambda _: progress(len(COLLECTORS) + 1)))
    return results


def clean_saved_research(root, progress):
    result = rebuild(root)
    progress(1)
    records, skipped = result["records"], result["skipped"]
    status = f"{records:,} cleaned records" + (f" · {skipped:,} unreadable rows" if skipped else "")
    return [{"source": "Research catalog", "status": status}]
