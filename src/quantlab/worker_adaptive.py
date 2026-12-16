"""Persist the adaptive book separately so a missing input cannot change the other plans."""

import json
import re
from datetime import date, timedelta

import numpy as np
import pandas as pd

from .calendars import sessions
from .strategies.weekly_adaptive import shadow_net, shadows, winner


def previous_weeks(days):
    groups = {}
    for day in days:
        groups.setdefault(date.fromisoformat(day).isocalendar()[:2], []).append(day)
    weeks = [g for g in groups.values() if g[0][:4] == g[-1][:4]]
    if len(weeks) < 5:
        raise ValueError("Insufficient calendar for adaptive returns")
    return weeks[-4:]


def past(first):
    d = date.fromisoformat(first)
    return sorted(
        sessions("XNYS", (d - timedelta(days=280)).isoformat(), (d - timedelta(days=1)).isoformat())
    )[-165:]


def validate(plan, first):
    days = past(first)
    if plan["entry"] != first or plan["signal"] != days[-1]:
        raise ValueError("Invalid adaptive signal date")
    if [r["week"] for r in plan["history"]] != [w[-1] for w in previous_weeks(days)]:
        raise ValueError("Stale adaptive history")
    if plan["choice"] != winner(plan["history"]):
        raise ValueError("Incorrect adaptive choice")
    for key, sizes in [("vote", (0, 3, 4, 5, 6)), ("pairs", (0, 4, 6))]:
        names = plan["books"][key]
        if (
            not isinstance(names, list)
            or len(names) not in sizes
            or len(set(names)) != len(names)
            or any(not re.fullmatch(r"[A-Z][A-Z.-]{0,13}", s) for s in names)
        ):
            raise ValueError("Invalid adaptive selections")
    return plan


def read_plan(folder, first):
    return validate(json.loads((folder / f"{first}.json").read_text(encoding="utf8")), first)


def compute(first, days, px, op, dollars, members, folder, seed, budget):
    if not all(t.index.equals(pd.to_datetime(days)) for t in (px, op, dollars)):
        raise ValueError("Adaptive data calendar mismatch")
    if px.SPY.isna().any() or (px.count(axis=1) < 0.95 * len(px.columns)).any():
        raise ValueError("Incomplete adaptive SIP coverage")
    history = []
    for week in previous_weeks(days):
        start, end = week[0], week[-1]
        if start < seed["entry"]:
            history.append(next(r for r in seed["history"] if r["week"] == end))
            continue
        if (folder / f"{start}.json").exists():
            saved = read_plan(folder, start)
            books = saved["books"]
            origin = "saved"
        else:
            i = days.index(start)
            books = shadows(px.iloc[i - 131 : i], dollars.iloc[i - 131 : i], members)
            origin = "reconstructed"
        history.append(
            dict(
                week=end,
                source=origin,
                **{
                    k: shadow_net(books[k], op.loc[start], px.loc[end], budget)
                    for k in ("pairs", "vote")
                },
            )
        )
    books = shadows(px.tail(131), dollars.tail(131), members)
    return validate(
        dict(
            entry=first,
            signal=days[-1],
            history=history,
            choice=winner(history),
            books=books,
            source="Alpaca SIP",
            slot=budget,
        ),
        first,
    )


def prepare(folder, first, broker, now, membership, seed, budget):
    days = past(first)
    names = sorted(set(membership) | {"SPY"})
    idx = pd.to_datetime(days)
    px = pd.DataFrame(np.nan, index=idx, columns=names)
    op = px.copy()
    dollars = px.copy()
    for adjustment in ("all", "split"):
        rows = []
        for i in range(0, len(names), 100):
            for bar in broker.history(
                names[i : i + 100],
                days[0],
                days[-1],
                "1Day",
                "sip",
                cutoff=now,
                adjustment=adjustment,
            ):
                rows.append((bar.session, bar.symbol, bar.close, bar.open, bar.volume))
        bars = pd.DataFrame(rows, columns=["date", "symbol", "close", "opening", "volume"])
        bars.date = pd.to_datetime(bars.date)
        bars = bars.set_index(["date", "symbol"])
        if adjustment == "all":
            px.update(bars.close.unstack())
            op.update(bars.opening.unstack())
        else:
            dollars.update((bars.volume * bars.close).unstack())
    members = pd.DataFrame(
        dict(ticker=list(membership), start=pd.to_datetime(list(membership.values())), end=pd.NaT)
    )
    plan = compute(first, days, px, op, dollars, members, folder, seed, budget)
    path = folder / f"{first}.json"
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(plan, indent=2, allow_nan=False), encoding="utf8")
    temp.replace(path)
    return plan
