"""Point-in-time calendars for the simulation. No provider credentials on public requests."""

import hashlib
import json
import re
from datetime import UTC, date, timedelta
from email.utils import parsedate_to_datetime
from urllib.request import Request, build_opener

from .calendars import schedule
from .data.providers import _RejectRedirects
from .domain import instant
from .weekly_watch import encode, write
from .worker_weekly import week_dates

MAX_AGE = timedelta(hours=96)
ARCHIVE = "wchen9/OhEarningsCal"


def cutoff(day):
    return schedule("XNYS", int(day[:4]))[day][0] - timedelta(minutes=15)


def targets(day):
    week = week_dates(day)
    i = week.index(day)
    if i + 1 == len(week):
        return []
    return [(day, "AMC"), (week[i + 1], "BMO")]


def read(url, agent="QuantLab calendar observation"):
    request = Request(url, headers={"User-Agent": agent, "Accept-Encoding": "identity"})
    with build_opener(_RejectRedirects()).open(request, timeout=12) as res:
        stamp = parsedate_to_datetime(res.headers["Date"])
        body = res.read(5000001)
        if len(body) > 5000000:
            raise ValueError("Oversized source")
        return body, stamp


def parse_calendar(raw, day, timing):
    page = raw.decode()
    d = date.fromisoformat(day)
    label = f"{d.strftime('%B')} {d.day}, {d.year}"
    if f"Earnings Calendar: {label}</title>" not in page:
        raise ValueError("Wrong calendar date")
    text = " ".join(re.sub("<[^>]+>", " ", page).split())
    if f"No earnings releases are scheduled for {d.strftime('%A')}, {label}." in text:
        return []
    counts = re.search(r"(\d+) before the open and (\d+) after the close", text)
    if not counts:
        raise ValueError("Missing calendar count")
    result = []
    for i, (tag, title) in enumerate([("BMO", "Before the Open"), ("AMC", "After the Close")]):
        section = re.search(r"Reporting " + title + r"</h2>\s*<ul[^>]*>(.*?)</ul>", page, re.S)
        items = (
            re.findall(r'<li class="cal-ssr-item([^"]*)">(.*?)</li>', section[1], re.S)
            if section
            else []
        )
        if len(items) != int(counts[i + 1]):
            raise ValueError("Incomplete calendar listing")
        for flags, part in items:
            symbol = re.search(r'class="cal-ssr-ticker">([A-Z0-9.\-]+)</span>', part)
            if not symbol:
                raise ValueError("Invalid calendar ticker")
            if timing == tag and not flags.strip() and "cal-ssr-unconf" not in part:
                result.append(symbol[1].replace("-", "."))
    return result


def snapshot(day, clock, fetch=read):
    rows = []
    hashes = []
    stamps = []
    for target, tag in targets(day):
        body, stamp = fetch("https://www.earningswhispers.com/calendar/" + target.replace("-", ""))
        stamps.append(stamp)
        hashes.append(hashlib.sha256(body).hexdigest())
        rows.extend([s, target, tag] for s in parse_calendar(body, target, tag))
    seen = clock()
    if seen > cutoff(day) or any(
        t > seen + timedelta(minutes=1) or cutoff(day) - t > MAX_AGE for t in stamps
    ):
        raise ValueError("Stale or late calendar")
    return dict(
        day=day,
        source="Earnings Whispers",
        asof=seen.isoformat(),
        seen=seen.isoformat(),
        rows=rows,
        sha256=hashes,
        dates=[d.isoformat() for d in stamps],
    )


def archived(day, clock, fetch=read):
    end = cutoff(day)
    until = end.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    raw, _ = fetch(f"https://api.github.com/repos/{ARCHIVE}/commits?until={until}&per_page=1")
    commit = json.loads(raw)[0]
    sha = commit["sha"]
    ts = instant(commit["commit"]["committer"]["date"])
    if not re.fullmatch("[a-f0-9]{40}", sha) or not timedelta(0) <= end - ts <= MAX_AGE:
        raise ValueError("Stale calendar archive")
    rows = []
    hashes = []
    for target, tag in targets(day):
        path = f"storedData/{target[:4]}/{target[5:7]}/{target}.json"
        body, _ = fetch(f"https://raw.githubusercontent.com/{ARCHIVE}/{sha}/{path}")
        data = json.loads(body)
        if data["date"] != target or (
            data["data"] is not None and not isinstance(data["data"], list)
        ):
            raise ValueError("Wrong archived schedule")
        hashes.append(hashlib.sha256(body).hexdigest())
        for r in data["data"] or []:
            if "eps" in r or "surprise" in r:
                raise ValueError("Results file")
            if r.get("time") == ("time-pre-market" if tag == "BMO" else "time-after-hours"):
                rows.append([r["symbol"].replace("-", "."), target, tag])
    return dict(
        day=day,
        source="025 archive",
        commit=sha,
        asof=ts.isoformat(),
        seen=clock().isoformat(),
        rows=rows,
        sha256=hashes,
    )


def collect(root, day, clock, fetch=read):
    if not targets(day):
        return dict(day=day, source="Week ends", rows=[])
    folder = root / "calendar" / day
    now = clock()
    end = cutoff(day)
    for path in sorted(folder.glob("*.json"), reverse=True):
        obj = json.loads(path.read_bytes())
        stamp = instant(obj["asof"])
        if (
            obj["day"] == day
            and stamp <= min(end, now)
            and end - stamp <= MAX_AGE
            and all((d, t) in targets(day) for _, d, t in obj["rows"])
            and (now >= end or now - stamp < timedelta(hours=1))
        ):
            return obj
    if now < end - MAX_AGE:
        raise ValueError("Too early")
    obj = snapshot(day, clock, fetch) if now <= end else archived(day, clock, fetch)
    key = instant(obj["asof"]).astimezone(UTC).strftime("%Y%m%dT%H%M%S%f")
    write(folder / (key + ".json"), encode(obj))
    return obj
