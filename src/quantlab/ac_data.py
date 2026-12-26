"""Bounded read-only shadow market data and EDGAR capture."""

import gzip
import json
from collections import defaultdict
from datetime import date, timedelta
from math import isfinite

from .ac_calendar import cutoff, read
from .calendars import schedule, sessions
from .data.providers import NY, credentials, sec_contact_ready
from .domain import instant
from .weekly_watch import MarketData, encode, fingerprint, normalize, write


def prior_days(day):
    start = (date.fromisoformat(day) - timedelta(days=130)).isoformat()
    return sorted(sessions("XNYS", start, day))[:-1][-75:]


def filing_rows(recent, day, days):
    windows = [
        (schedule("XNYS", int(d[:4]))[d][1], cutoff(end), end)
        for d, end in zip(days[-40:], days[-39:] + [day])
    ]
    out = defaultdict(set)
    for form, stamp, items in zip(
        *(recent[k] for k in ("form", "acceptanceDateTime", "items")), strict=True
    ):
        if form != "8-K":
            continue
        when = instant(stamp)
        for start, end, d in windows:
            if start <= when <= end:
                codes = set(items.replace(" ", "").split(","))
                if "2.02" in codes:
                    out[d].add("earn")
                elif codes.intersection({"1.01", "2.01", "7.01", "8.01"}):
                    out[d].add("other")
                break
    return {d: sorted(v) for d, v in out.items()}


def cached(path, producer):
    if path.exists():
        return json.loads(gzip.decompress(path.read_bytes()))
    result = producer()
    write(path, gzip.compress(encode(result), compresslevel=2, mtime=0))
    return result


class Sources:
    def __init__(self, root, clock, wait):
        self.root = root
        self.clock = clock
        self.wait = wait

    def filings(self, day, info, days):
        agent = credentials().get("SEC_USER_AGENT", "")
        if not sec_contact_ready(agent) or self.clock() < cutoff(day):
            raise ValueError("SEC unavailable")
        result = defaultdict(dict)
        for cik in sorted({v[1] for v in info.values() if v[1] and v[2] != "other"}):
            path = self.root / day / "sec" / f"{cik:010d}.json"
            if not path.exists():
                self.wait(0.5)
                body, stamp = read(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", agent)
                obj = json.loads(body)
                if (
                    int(obj["cik"]) != cik
                    or stamp < cutoff(day)
                    or stamp > self.clock() + timedelta(minutes=2)
                ):
                    raise ValueError("Stale submissions or issuer mismatch")
                rows = filing_rows(obj["filings"]["recent"], day, days)
                write(
                    path, encode(dict(cik=cik, day=day, seen=self.clock().isoformat(), rows=rows))
                )
            record = json.loads(path.read_bytes())
            if record["day"] != day or record["cik"] != cik:
                raise ValueError("Wrong filing cache")
            for d, items in record["rows"].items():
                result[d][str(cik)] = items
        return dict(result)

    def pages(self, kind, symbols, start, end, feed="sip", **options):
        market = MarketData()
        names = sorted(set(symbols))
        for i in range(0, len(names), 100):
            batch = names[i : i + 100]
            params = dict(
                symbols=",".join(batch),
                start=start.isoformat(),
                end=end.isoformat(),
                feed=feed,
                asof="-",
                sort="asc",
                limit=10000,
                **options,
            )
            seen = set()
            for _ in range(60):
                self.wait(1.0)
                data = market.read(kind, **params)
                for s, rows in (data[kind] or {}).items():
                    if s not in batch:
                        raise ValueError("Unknown symbol")
                    for r in rows:
                        when = instant(r["t"])
                        if not start <= when <= end:
                            raise ValueError("Outside historical window")
                        yield s, r, when
                token = data.get("next_page_token")
                if not token:
                    break
                if token in seen:
                    raise ValueError("Repeated continuation")
                seen.add(token)
                params["page_token"] = token
            else:
                raise ValueError("Incomplete market history")

    def frames(self, day, names):
        """Study clock. Do not mix local poll timestamps with historical quote timestamps."""
        start = schedule("XNYS", int(day[:4]))[day][0]
        end = start + timedelta(seconds=299)

        def load():
            quotes = defaultdict(list)
            bars = defaultdict(dict)
            for s, r, t in self.pages(
                "bars", names, start, end, "iex", timeframe="1Min", adjustment="raw"
            ):
                minute = int((t - start).total_seconds() // 60)
                if 0 < float(r["o"]) < float("inf") and 0 < float(r["c"]) < float("inf"):
                    bars[s][str(minute)] = [str(r["o"]), str(r["c"])]
            for s, r, _ in self.pages("quotes", names, start, end, "iex"):
                quotes[s].append(normalize(r, start))
            if not bars or not quotes:
                raise ValueError("Missing IEX session")
            frames = []
            for sec in range(60, 300, 20):
                last = {
                    s: next((q for q in reversed(seq) if q["at"] <= sec), None)
                    for s, seq in quotes.items()
                }
                completed = {
                    s: {k: v for k, v in b.items() if int(k) < sec // 60} for s, b in bars.items()
                }
                frames.append(dict(second=sec, bars=completed, quotes=last))
            return frames

        return cached(self.root / day / f"iex-{fingerprint(sorted(names))}.json.gz", load)

    def history(self, day, names, days):
        def load():
            start = schedule("XNYS", int(days[0][:4]))[days[0]][0] - timedelta(hours=10)
            end = schedule("XNYS", int(days[-1][:4]))[days[-1]][1]
            data = defaultdict(dict)
            for s, r, t in self.pages(
                "bars", names, start, end, timeframe="1Day", adjustment="all"
            ):
                d = t.astimezone(NY).date().isoformat()
                if d in days and all(
                    0 < float(r[k]) and isfinite(float(r[k])) for k in ("o", "c", "v")
                ):
                    data[s][d] = {k: float(r[k]) for k in ("o", "c", "v")}
            if len(data.get("SPY", {})) != len(days):
                raise ValueError("Incomplete benchmark bars")
            return dict(data)

        return cached(self.root / day / "daily.json.gz", load)

    def opens(self, day, names):
        start = schedule("XNYS", int(day[:4]))[day][0]
        end = start + timedelta(seconds=59)
        return {
            s: float(r["o"])
            for s, r, t in self.pages("bars", names, start, end, timeframe="1Min", adjustment="raw")
            if t == start and 0 < float(r["o"]) < float("inf")
        }

    def tape(self, day, minute, names):
        opening, closing = schedule("XNYS", int(day[:4]))[day]
        anchor = (closing if minute < 0 else opening) + timedelta(minutes=minute)
        end = anchor + timedelta(seconds=60)
        if self.clock() < end + timedelta(minutes=16):
            raise ValueError("Awaiting delayed quotes")

        def load():
            data = {s: [] for s in names}
            for s, r, _ in self.pages("quotes", names, anchor - timedelta(seconds=10), end):
                q = normalize(r, anchor)
                if data[s] and data[s][-1]["at"] > q["at"]:
                    raise ValueError("Out of order")
                data[s].append(q)
            return data

        if not names:
            return {}
        return cached(self.root / day / f"{minute}-{fingerprint(sorted(names))}.json.gz", load)
