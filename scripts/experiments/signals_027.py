"""027. Point-in-time reporting environment, insider conviction and peer evidence."""

import gzip
import hashlib
import json
import re
import subprocess
import zipfile
from collections import defaultdict
from datetime import date, timedelta

import facts_027 as sec
import insider_recovery_008 as insider
import numpy as np
import pandas as pd

old, OUT = sec.signals, sec.OUT / "confirmed"
cal, events = old.cal, old.events
check = old.ref.weekly.check


def money(text):
    v = str(text).replace("$", "").replace(",", "").strip()
    try:
        return float(v.replace("(", "-").replace(")", ""))
    except ValueError:
        return np.nan


def confirmed(actual, estimate, surprise):
    # Before release the EPS slot can contain last year's actual. A numeric
    # surprise reconciled to this quarter's estimate distinguishes reported data.
    return (
        np.isfinite(estimate)
        and estimate != 0
        and abs(100 * (actual - estimate) / abs(estimate) - surprise) < 0.06
    )


def earnings():
    """The first committed actual paired with a forecast is usable from that commit."""
    log = subprocess.check_output(
        cal.GIT
        + [
            "log",
            "--first-parent",
            "--reverse",
            "--format=T %ct %H",
            "--raw",
            "--no-abbrev",
            "--no-renames",
            cal.TIP,
            "--",
            "storedData/",
        ],
        text=True,
    )
    records = {}
    with subprocess.Popen(
        cal.GIT + ["cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as proc:
        for line in log.splitlines():
            if line.startswith("T "):
                _, ts, commit = line.split()
                when = pd.Timestamp(int(ts), unit="s", tz="UTC")
                continue
            if not line.startswith(":") or not line.endswith(".json"):
                continue
            blob, status, path = line.split()[3:6]
            target = path.split("/")[-1][:-5]
            if status == "D" or not re.fullmatch(r"202[56]-\d\d-\d\d", target):
                continue
            if not 0 <= (when.date() - date.fromisoformat(target)).days <= 7:
                continue
            proc.stdin.write((blob + "\n").encode())
            proc.stdin.flush()
            header = proc.stdout.readline().split()
            raw = proc.stdout.read(int(header[2]))
            assert proc.stdout.read(1) == b"\n"
            data = json.loads(raw)
            if data.get("date") != target:
                continue
            for r in data.get("data") or []:
                actual, estimate = money(r.get("eps")), money(r.get("epsForecast"))
                if confirmed(actual, estimate, money(r.get("surprise"))):
                    symbol = r["symbol"].replace(".", "-")
                    records.setdefault(
                        (target, symbol),
                        dict(
                            day=target,
                            symbol=symbol,
                            asof=when.isoformat(),
                            commit=commit,
                            actual=actual,
                            estimate=estimate,
                        ),
                    )
        proc.stdin.close()
        if proc.wait():
            raise ValueError("Archive read failed")
    return pd.DataFrame(records.values())


def revenues():
    digest = hashlib.sha256()
    data = {}
    for cik in sec.universe():
        raw = gzip.decompress((sec.CACHE / f"{cik:010d}.json.gz").read_bytes())
        digest.update(str(cik).encode() + raw)
        series = []
        for tag, rows in json.loads(raw).items():
            # Only original discrete quarters, excluding later comparative re-filings.
            unique = {}
            for r in sorted(rows, key=lambda x: x["filed"]):
                end = date.fromisoformat(r["end"])
                if (
                    75 <= (end - date.fromisoformat(r["start"])).days <= 105
                    and 0 <= (date.fromisoformat(r["filed"]) - end).days <= 100
                    and r["val"] > 0
                ):
                    unique.setdefault(end, (r["filed"], r["val"], r["accn"]))
            if unique:
                series.append((tag, unique))
        data[cik] = series
    return data, digest.hexdigest()


def revenue_vote(series, reported, today):
    # Forecast current sales as last year's same quarter grown by the previous
    # quarter's year-on-year rate. Require all forecast inputs before announcement.
    for tag, panel in series:
        for end in sorted(panel, reverse=True):
            filed, value, acc = panel[end]
            if (
                not reported <= filed < today
                or not 0 <= (date.fromisoformat(reported) - end).days <= 95
            ):
                continue
            values = []
            for lag in (91, 365, 456):
                choices = [
                    (abs((end - d).days - lag), r[1])
                    for d, r in panel.items()
                    if abs((end - d).days - lag) <= 12 and r[0] < reported
                ]
                if not choices:
                    break
                values.append(min(choices)[1])
            if len(values) == 3:
                prev, last, before = values
                diff = value / (last * prev / before) - 1
                return int(diff > 0.01) - int(diff < -0.01), filed, acc, tag
    return 0, "", "", ""


def purchases():
    titles = {}
    for q, digest in insider.HASHES.items():
        with zipfile.ZipFile(check(insider.OUT / (q + "_form345.zip"), digest)) as z:
            frame = insider.read_table(z, "REPORTINGOWNER", "RPTOWNER_TITLE")
            titles.update(zip(frame.ACCESSION_NUMBER, frame.RPTOWNER_TITLE))
    frame = pd.read_csv(check(insider.OUT / "purchases.csv", events.PURCHASES))
    data = defaultdict(list)
    for r in frame.itertuples():
        title = titles[r.accession]
        senior = bool(re.search(r"\b(CEO|CFO|chief (executive|financial))\b", title, re.I))
        data[r.ticker].append((date.fromisoformat(r.filed), r.value, r.RPTOWNERCIK, senior))
    return data


def conviction(rows, today):
    if today > date(2026, 9, 30):
        return 0
    history = [r for r in rows if 0 < (today - r[0]).days <= 90]
    owners = {r[2] for r in history}
    return sum(
        [
            sum(r[1] for r in history) >= 500000,
            any(r[3] for r in history),
            len(history) > len(owners),
            len(owners) > 1,
        ]
    )


def build():
    OUT.mkdir(exist_ok=True)
    eps = earnings()
    print("Archived EPS", len(eps), flush=True)
    owners = purchases()
    revenue, digest = revenues()
    eps_map = {(r.day, r.symbol): r for r in eps.itertuples()}
    plans = pd.read_csv(
        check(
            old.OUT / "signals.csv",
            "4012481953cbbc95a979c550e1d019e4110faab62c866c5400d2ed2b37b560f2",
        )
    ).query("rule in ['B','D']")
    px, op, _, _ = old.ref.weekly.load(old.ref.END)
    gap = op / px.shift() - 1
    gap = gap.sub(gap.SPY, axis=0)
    reports, sha = events.overnight(px.index)
    assert sha == old.SEC
    meta = {}
    for y, h in old.ref.SECTORS.items():
        meta[y] = {
            r.Symbol.replace(".", "-"): int(r.CIK)
            for r in pd.read_csv(check(sec.sec.PREV / f"{y}-sectors.csv", h)).itertuples()
        }
    past = defaultdict(list)
    gaps = defaultdict(list)
    for (day, cik), items in reports.items():
        if "earn" not in items or day.year not in meta:
            continue
        j = px.index.get_loc(day)
        past[cik].append(j)
        for symbol, c in meta[day.year].items():
            if c == cik and symbol in gap and np.isfinite(gap.at[day, symbol]):
                gaps[j].append(gap.at[day, symbol])
                break
    features, evidence = [], []
    for (day, s), group in plans.groupby(["day", "symbol"]):
        cutoff = events.session(day)[0] - timedelta(minutes=15)
        assert all(pd.to_datetime(group["asof"], utc=True) <= cutoff)
        i = px.index.get_loc(pd.Timestamp(day))
        realized = [v for j in range(i - 20, i) for v in gaps[j]]
        environment = int(np.sign(np.median(realized))) if len(realized) >= 10 else 0
        today = date.fromisoformat(day)
        votes = 0
        for peer in sorted(set(",".join(group.source).split(","))):
            cik = meta[today.year][peer]
            j = max(k for k in past[cik] if i - 10 <= k < i)
            dates = [str(px.index[k].date()) for k in (j - 1, j)]
            matches = [
                eps_map[d, peer]
                for d in dates
                if (d, peer) in eps_map and pd.Timestamp(eps_map[d, peer].asof) <= cutoff
            ]
            actual = matches[0] if len(matches) == 1 else None
            eps_vote = int(np.sign(actual.actual - actual.estimate)) if actual else 0
            rv, filed, acc, tag = revenue_vote(
                revenue.get(cik, []), actual.day if actual else dates[0], day
            )
            votes += eps_vote + rv
            evidence.append(
                dict(
                    day=day,
                    symbol=s,
                    peer=peer,
                    reaction=dates[1],
                    eps_vote=eps_vote,
                    eps_asof=actual.asof if actual else "",
                    eps_commit=actual.commit if actual else "",
                    sales_vote=rv,
                    filed=filed,
                    accession=acc,
                    tag=tag,
                )
            )
        features.append(
            dict(
                day=day,
                symbol=s,
                environment=environment,
                reports=len(realized),
                conviction=conviction(owners[s], today),
                insider="D" in set(group.rule),
                only_insider=set(group.rule) == {"D"},
                surprise=int(np.sign(votes)),
            )
        )
    hashes = dict(revenue=digest, calendar=cal.TIP, filings=sha, owners=insider.HASHES)
    for name, rows in [("eps", eps), ("features", features), ("peers", evidence)]:
        frame = pd.DataFrame(rows)
        raw = frame.to_csv(index=False, lineterminator="\n").encode()
        events.store(OUT / (name + ".csv"), raw)
        hashes[name] = hashlib.sha256(raw).hexdigest()
    events.store(OUT / "input.json", json.dumps(hashes, indent=2).encode())
    print(hashes["features"], len(features), len(evidence))


if __name__ == "__main__":
    build()
