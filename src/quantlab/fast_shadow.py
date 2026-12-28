"""Independent weekly simulation. No execution adapter or writable ledger."""

import gzip
import json
import re
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal as D

from . import weekly_latency
from .ac_data import Sources
from .ac_watch import seed_session
from .fast_report import render
from .weekly_outcomes import FAST_VERSION
from .weekly_trial import CUTOFF, Book, confirmed, sample
from .weekly_watch import actual, encode, fingerprint, normalize, write

# The raw IEX input format is independent of the report's eligibility policy.
INPUT_VERSION = "bc-033-v1"


def names_for(seed):
    names = sorted({s for seq in seed["picks"].values() for s in seq})
    if not 0 < len(names) <= 64 or not all(
        re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", s) for s in names
    ):
        raise ValueError("Invalid universe")
    return names


def reconstruct(source: Sources, opening, names):
    """Use completed IEX bars and the last quote available at each five-second boundary."""
    end = opening + timedelta(seconds=CUTOFF)
    quotes, bars = defaultdict(list), {}
    for symbol, row, stamp in source.pages(
        "bars", names, opening, end, "iex", timeframe="1Min", adjustment="raw"
    ):
        if stamp == opening and 0 < float(row["o"]) < float("inf"):
            bars[symbol] = {"0": [str(row["o"]), str(row["c"])]}
    for symbol, row, _ in source.pages("quotes", names, opening, end, "iex"):
        q = normalize(row, opening)
        if quotes[symbol] and q["at"] < quotes[symbol][-1]["at"]:
            raise ValueError("Unsorted IEX data")
        quotes[symbol].append(q)
    if not bars or not quotes:
        raise ValueError("Missing IEX session")
    return [
        dict(
            second=t,
            bars=bars,
            quotes={
                s: q
                for s, seq in quotes.items()
                if (q := next((v for v in reversed(seq) if v["at"] <= t), None))
            },
        )
        for t in range(60, CUTOFF, 5)
    ]


def simulate(session, frames, tape, fast=True, closed=True):
    seed = session["seed"]
    if seed["already_started"] or fingerprint(seed["picks"]) != session["plan"]:
        raise ValueError("Need a clean pre-entry plan")
    # 'fast' keeps the original fixed allocation and cap but does not stop another symbol.
    book = Book(seed, "fast" if fast else "original", set())
    last, used, checks = 0, {}, 0
    for frame in frames:
        sec = frame["second"]
        if not (60 <= sec < CUTOFF and sec > last):
            raise ValueError("Invalid polling timeline")
        if not fast and sec % 20:
            continue
        if tape is not None:
            confirmed(book, tape, last, sec)
        else:
            sample(book, frame, used)
        book.decide_verified(frame, session["frames"])
        checks += 1
        last = sec
    if closed:
        if tape is not None:
            confirmed(book, tape, last, CUTOFF)
        book.request_expiry()
        for row in book.pending():
            book.confirm_expiry(row)
    summary = book.report()
    assert sum(r["spent"] for r in book.rows) <= seed["available"]
    assert summary["redistributed"] == 0
    return dict(**summary, checks=checks, last=last)


def metrics(rows, session):
    filled = [r for r in rows if r["spent"] > 0]
    net = D(0)
    for r in filled:
        mark = session.get("marks", {}).get(r["arm"] + "|" + r["symbol"])
        if not mark or (not mark.get("exit") and mark["day"] != session.get("marked")):
            net = None
            break
        net += D(r["qty"]) * D(mark["bid"]) * D("99.92") - D(r["spent"]) * D("1.0008") - 2
    return dict(
        fills=len(filled),
        spent=sum(r["spent"] for r in filled),
        net=round(net) if net is not None and session.get("marked") else None,
    )


def compare(session, paper, model, phase, control=None, recorded=None):
    rows = model["rows"]
    index = {(r["arm"], r["symbol"]): r for r in paper}
    matched = []
    for r in rows:
        item = index.get((r["arm"], r["symbol"]), {})
        matched.append(
            dict(
                arm=r["arm"],
                symbol=r["symbol"],
                paper=item.get("spent", 0),
                paperQty=item.get("qty", "0"),
                simulated=r["spent"],
                status=r["reason"],
                decision=r.get("decision"),
                fill=r.get("fill"),
                avg=r.get("avg"),
                paperAvg=item.get("avg"),
            )
        )
    keys = {(t["arm"], t["symbol"]) for t in rows}
    return dict(
        version=FAST_VERSION,
        day=session["day"],
        plan=session["plan"],
        phase=phase,
        marked=session.get("marked"),
        polls=model["checks"],
        last=model["last"],
        submitted=model["submitted"],
        reserved=model["reserved"],
        available=session["seed"]["available"],
        planned=len(rows),
        paper=metrics([r for k, r in index.items() if k in keys], session),
        fast=metrics(rows, session),
        control=metrics(control["rows"], session) if control else None,
        recorded=metrics(recorded["rows"], session) if recorded else None,
        recordedPolls=recorded["checks"] if recorded else 0,
        unchecked=sum(r["reason"] == "unverified" for r in rows),
        rows=matched,
    )


def publish(folder, session, paper, frames, phase, tape=None, live=None, profile=None):
    audited = tape is not None
    if audited and (
        not all(tape.get(s) for s in names_for(session["seed"]))
        or [f["second"] for f in frames] != list(range(60, 300, 5))
    ):
        raise ValueError("Incomplete paired replay")
    model = simulate(session, frames, tape, closed=phase != "live")
    control = simulate(session, frames, tape, fast=False) if audited else None
    captured = simulate(session, live, tape) if live and audited else None
    result = compare(session, paper, model, phase, control, captured)
    if audited and profile:
        scenario = weekly_latency.replay(session, live or frames, tape, paper, profile)
        if scenario:
            delayed = scenario.pop("rows")
            result["adjusted"] = metrics(delayed, session)
            result["latency"] = scenario
            for r, adj in zip(result["rows"], delayed, strict=True):
                r["adjusted"] = adj["spent"]
                r["source"] = adj.get("source", "model")
    day = session["day"]
    write(folder / f"{day}.json", encode(result))
    render(folder, result)
    return result


def audited_run(root, account, path, source, backfill=False):
    from .domain import instant

    session, tape = seed_session(path, path.stem)
    day = path.stem
    folder = root / "bc-shadow" / fingerprint(account)
    cache = folder / f"{day}.iex.gz"
    tag = fingerprint([session["seed"], session["audit"]["sha"], INPUT_VERSION])
    if cache.exists():
        saved = json.loads(gzip.decompress(cache.read_bytes()))
        if saved["tag"] != tag or saved["digest"] != fingerprint(saved["frames"]):
            raise ValueError("Changed historical inputs")
        frames = saved["frames"]
    else:
        frames = reconstruct(source, instant(session["opening"]), names_for(session["seed"]))
        write(
            cache, gzip.compress(encode(dict(tag=tag, digest=fingerprint(frames), frames=frames)))
        )
    livefile = folder / f"{day}.live.json"
    live = json.loads(livefile.read_bytes()) if livefile.exists() else None
    paper = actual(root / "research.sqlite", account, day)
    old = folder / f"{day}.json"
    prior = json.loads(old.read_bytes()) if old.exists() else {}
    phase = "backfill" if backfill or prior.get("phase") == "backfill" else "audited"
    profile = weekly_latency.evidence(root / "research.sqlite", account, session)
    return publish(folder, session, paper, frames, phase, tape, live, profile)
