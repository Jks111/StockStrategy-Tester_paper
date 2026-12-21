"""Read dated Nasdaq schedule files from a bare public calendar archive. Never check out code."""

import bisect
import hashlib
import json
import subprocess
from collections import Counter
from datetime import timedelta

import events_024 as events
import pandas as pd

OUT = events.OUT.parent / "ql-cycle-025"
GIT = ["git", "--git-dir", str(OUT / "calendar.git")]
TIP = "0d6ba365743f873c4c228997bb08a73863849120"


def select(commits, cutoff):
    pos = bisect.bisect_right(commits, (int(cutoff.timestamp()), "z")) - 1
    if pos >= 0 and cutoff.timestamp() - commits[pos][0] <= 96 * 3600:
        return commits[pos]
    return None


def planned(row, timing):
    # Actual-result files have different fields. Never treat them as advance schedules.
    return row.get("time") == timing and "eps" not in row and "surprise" not in row


def extract(days):
    history = subprocess.check_output(
        GIT + ["log", "--first-parent", "--format=%ct %H", TIP], text=True
    )
    commits = sorted((int(t), h) for t, h in (line.split() for line in history.splitlines()))
    print("Commits", len(commits), pd.to_datetime(commits[0][0], unit="s"), flush=True)
    records, checks = [], []
    counts = Counter()
    digest = hashlib.sha256()
    with subprocess.Popen(
        GIT + ["cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as proc:
        for i in range(len(days) - 1):
            today, tomorrow = days[i : i + 2]
            if today.to_period("W") != tomorrow.to_period("W"):
                continue
            day = today.date().isoformat()
            cutoff = events.session(day)[0] - timedelta(minutes=15)
            chosen = select(commits, cutoff)
            if chosen is None:
                counts["stale"] += 1
                continue
            ts, sha = chosen
            stamp = pd.Timestamp(ts, unit="s", tz="UTC")
            assert stamp <= cutoff
            for date, timing in [(today, "time-after-hours"), (tomorrow, "time-pre-market")]:
                target = date.date().isoformat()
                file = f"storedData/{target[:4]}/{target[5:7]}/{target}.json"
                proc.stdin.write(f"{sha}:{file}\n".encode())
                proc.stdin.flush()
                header = proc.stdout.readline().split()
                if header[-1] == b"missing":
                    counts["missing"] += 1
                    continue
                assert header[1] == b"blob"
                raw = proc.stdout.read(int(header[2]))
                assert proc.stdout.read(1) == b"\n"
                digest.update(sha.encode() + file.encode() + raw)
                data = json.loads(raw)
                if data.get("date") != target:
                    counts["wrong_date"] += 1
                    continue
                rows = data.get("data") or []
                counts.update(r.get("time") for r in rows)
                checks.append(
                    dict(
                        day=day,
                        scheduled=target,
                        asof=stamp.isoformat(),
                        commit=sha,
                        file=file,
                        blob=header[0].decode(),
                        rows=len(rows),
                    )
                )
                for row in rows:
                    if planned(row, timing):
                        records.append(
                            dict(
                                day=day,
                                scheduled=target,
                                asof=stamp.isoformat(),
                                commit=sha,
                                symbol=row["symbol"].replace(".", "-"),
                                timing=timing,
                            )
                        )
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("Calendar read failed")
    print(counts, digest.hexdigest())
    frame = pd.DataFrame(records)
    print(frame.groupby([frame.day.str[:4], "timing"]).size(), len(checks))
    return frame, pd.DataFrame(checks), digest.hexdigest()


if __name__ == "__main__":
    days = events.ref.weekly.load(events.ref.END)[0].loc["2025":].index
    frame, checks, digest = extract(days)
    for name, data in [("calendar", frame), ("vintages", checks)]:
        events.store(OUT / (name + ".csv"), data.to_csv(index=False, lineterminator="\n").encode())
    events.store(OUT / "archive.sha256", digest.encode())
