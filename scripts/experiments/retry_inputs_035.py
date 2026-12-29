"""Build the historical data request list for study 035, with no broker access."""

import gzip
import hashlib
import json
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Lock
from urllib.parse import urlencode

import allocation_014 as ref
import numpy as np

from quantlab.calendars import schedule
from quantlab.strategies.weekly_adaptive import peer_signals

OUT = ref.OUT.parent / "ql-cycle-035"
CACHE = OUT / "market"
SPEC = OUT / "selection.json"


def extra_pairs(px, dollars, members, original):
    """Continue the exact weekly peer selection past its three-pair stopping point."""
    active = members[
        (members.start <= px.index[0]) & (members.end.isna() | (members.end > px.index[-1]))
    ]
    valid = (px.gt(0) & dollars.gt(0)).all() & (dollars.iloc[-23:-3].median() > 20e6)
    names = sorted((set(active.ticker) & set(valid.index[valid])) - {"GOOG", "FOX", "NWS", "SPY"})
    x, spy = px[names].to_numpy(), px.SPY.to_numpy()
    excess = (x[1:] / x[:-1] - 1) - (spy[1:] / spy[:-1] - 1)[:, None]
    corr = np.corrcoef(excess[:-3], rowvar=False)
    np.fill_diagonal(corr, -np.inf)
    near = np.argsort(-corr, axis=1, kind="stable")[:, :8]
    shock = x[-1] / x[-4] - spy[-1] / spy[-4]
    activity = (dollars[names].iloc[-3:].mean() / dollars[names].iloc[-23:-3].median()).to_numpy()
    strength = shock * np.sqrt(np.minimum(activity, 4))
    used, pairs = [], []
    for i in np.argsort(-strength, kind="stable"):
        if i in used or shock[i] <= 0 or activity[i] <= 1 or (shock[near[i]] > 0).sum() < 5:
            continue
        candidates = near[i]
        gap = shock[i] - shock[candidates]
        lift = excess[-1, candidates]
        link = corr[i, candidates]
        score = np.where((gap > 0) & (lift > 0) & (link >= 0.25), gap * lift * link, 0)
        for k in np.argsort(-score, kind="stable"):
            j = candidates[k]
            if score[k] <= 0 or j in used or (used and corr[np.ix_([i, j], used)].max() > 0.6):
                continue
            pairs.append((names[i], names[j], [names[z] for z in candidates]))
            used.extend([i, j])
            break
        if len(pairs) == 6:
            break
    assert pairs[: len(original)] == original
    return pairs[len(original) :]


def vote_rank(px, dollars, members):
    scores = peer_signals(px, dollars, members).scores
    nominees = set()
    for col in scores:
        nominees.update(
            scores.loc[scores[col] > 0, col]
            .sort_values(ascending=False, kind="stable")
            .head(12)
            .index
        )
    return list(
        scores.rank(pct=True)
        .loc[sorted(nominees)]
        .mean(axis=1)
        .sort_values(ascending=False, kind="stable")
        .index
    )


def ranks(px, volume, members, k, vote):
    h, v = px.iloc[k - 64 : k], volume.iloc[k - 64 : k]
    pairs, leaders, followers, _ = ref.weekly.choose(h, v, members)
    extra = extra_pairs(h, v, members, pairs)
    joint = [s for a, b, _ in pairs for s in (a, b)]
    half = len(pairs)
    mix = ref.weekly.independent(leaders, followers, 2 * half)
    ranking = vote_rank(px.iloc[k - 131 : k], volume.iloc[k - 131 : k], members) if vote else []
    orig = dict(
        joint=joint,
        adaptive=ranking[:6] if vote else joint,
        followers=followers[: 2 * half],
        mix=mix,
    )
    backups = {}
    for arm, names in orig.items():
        for j, s in enumerate(names):
            if arm == "mix":
                pool = leaders if j < half else followers
                depth = half
            elif arm == "followers":
                pool, depth = followers, len(names)
            elif arm == "adaptive" and vote:
                pool, depth = ranking, len(names)
            else:
                pool, depth = [p[j % 2] for p in extra], half
            backups[arm + "/" + s] = [u for u in pool if u not in names][:depth]
    return orig, backups, pairs + extra


def build():
    px, _, volume, members = ref.weekly.load(ref.END)
    dates = px.loc["2025-01-01" : ref.END].index
    plans = ref.old.plan_weekly(px, volume, members, dates)
    flags = ref.old.source("004/decisions.csv").set_index("entry").use_vote_recent
    weeks = {}
    for i, plan in plans.items():
        day = str(dates[i].date())
        k = px.index.get_loc(dates[i])
        vote = bool(flags.loc[day])
        originals, backups, pairs = ranks(px, volume, members, k, vote)
        for arm, names in originals.items():
            assert set(names) == {t.ticker for t in plan if t.arm == arm}, (day, arm)
        names = sorted({n for seq in backups.values() for n in seq})
        last = max(t.j for t in plan)
        weeks[day] = dict(
            days=[str(d.date()) for d in dates[i : last + 1]],
            signal=str(px.index[k - 1].date()),
            vote=vote,
            originals=originals,
            backups=backups,
            pairs=pairs,
            names=names,
        )
    assert len(weeks) == 100
    OUT.mkdir(exist_ok=True)
    data = json.dumps(weeks, sort_keys=True).encode()
    if SPEC.exists():
        assert SPEC.read_bytes() == data
    else:
        SPEC.write_bytes(data)
    print("Validated 100 weekly rankings", hashlib.sha256(data).hexdigest(), flush=True)
    return weeks


def jobs(weeks):
    requests = {}
    for day, w in weeks.items():
        original = {n for group in w["originals"].values() for n in group}
        for date in w["days"]:
            names = set(w["names"])
            if date == day:
                names -= original
            else:
                names |= original
            requests[date] = sorted(n.replace("-", ".") for n in names)
    return requests


SPEC_SHA = "263cacbedc29741afca0035b4802c139ed0ecddffbfc0f4a4e17cbc7b6aef4c1"


def collect(request):
    """Optional historical market-data adapter. Caller provides a read-only request function."""
    from quantlab.domain import instant

    assert hashlib.sha256(SPEC.read_bytes()).hexdigest() == SPEC_SHA
    CACHE.mkdir(exist_ok=True)
    guard = Lock()
    counts = defaultdict(int)
    next_time = [0.0]
    start = time.monotonic()

    def pages(names, feed, kind, opening):
        params = dict(symbols=",".join(names), feed=feed, asof="-", sort="asc", limit=10000)
        bars = kind == "bars"
        if bars:
            params.update(timeframe="1Min", adjustment="raw")
        params.update(
            start=(
                opening + timedelta(seconds=50 if not bars and feed == "sip" else 0)
            ).isoformat(),
            end=(opening + timedelta(seconds=59 if bars else 300)).isoformat(),
        )
        result = {n: [] for n in names}
        seen = set()
        while True:
            for retry in range(6):
                with guard:
                    time.sleep(max(0, next_time[0] - time.monotonic()))
                    next_time[0] = time.monotonic() + 0.38
                    counts["requests"] += 1
                try:
                    data = request(
                        "https://data.alpaca.markets/v2/stocks/" + kind + "?" + urlencode(params)
                    )
                    break
                except Exception as error:
                    if not getattr(error, "retryable", False) or retry == 5:
                        raise
                    time.sleep(2**retry)
            for n, rows in (data[kind] or {}).items():
                if bars:
                    result[n].extend(b["o"] for b in rows if instant(b["t"]) == opening)
                else:
                    result[n].extend([q["t"], q["bp"], q["ap"], q["bs"], q["as"]] for q in rows)
            token = data.get("next_page_token")
            if not token:
                return result
            assert token not in seen
            seen.add(token)
            params["page_token"] = token

    def one(item):
        day, names = item
        dest = CACHE / (day + ".json.gz")
        if dest.exists():
            assert json.loads(gzip.decompress(dest.read_bytes()))["names"] == names
            return
        opening = schedule("XNYS", int(day[:4]))[day][0]
        # Request consolidated data only where the IEX stream might qualify.
        bars = pages(names, "iex", "bars", opening)
        have = [s for s in names if bars[s]]
        quotes = pages(have, "iex", "quotes", opening) if have else {}
        selected = [
            s
            for s in have
            if any(0.99 * bars[s][0] - 1e-8 <= q[2] <= 1.01 * bars[s][0] + 1e-8 for q in quotes[s])
        ]
        sip_open = pages(selected, "sip", "bars", opening) if selected else {}
        orders = [s for s in selected if sip_open[s]]
        tape = pages(orders, "sip", "quotes", opening) if orders else {}
        data = dict(day=day, names=names, opens=bars, iex=quotes, sip_open=sip_open, sip=tape)
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(
            gzip.compress(
                json.dumps(data, sort_keys=True, separators=(",", ":")).encode(),
                compresslevel=2,
                mtime=0,
            )
        )
        tmp.replace(dest)
        with guard:
            counts["days"] += 1
            if counts["days"] in (1, 5) or counts["days"] % 20 == 0:
                print(dict(counts), "elapsed", round(time.monotonic() - start), flush=True)

    tasks = jobs(json.loads(SPEC.read_bytes()))
    for year in (2025, 2026):
        schedule("XNYS", year)
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(one, item) for item in tasks.items()]
        try:
            for f in futures:
                f.result()
        finally:
            for f in futures:
                f.cancel()
    print("finished", dict(counts), flush=True)


if __name__ == "__main__":
    weeks = build()
    print(len(jobs(weeks)), sum(map(len, jobs(weeks).values())))
