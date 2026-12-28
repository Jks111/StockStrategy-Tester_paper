"""Independent local observer. Only GET activity and fixed read-only market-data routes."""

import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VAR = ROOT / "var"
OUT = VAR / "bc-shadow"
DB = VAR / "research.sqlite"


def guard(event, args):
    if (
        event == "open"
        and isinstance(args[0], (str, bytes))
        and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
    ):
        if not Path(os.fsdecode(args[0])).resolve().is_relative_to(OUT.resolve()):
            raise PermissionError("Output outside observation folder")
    if event == "sqlite3.connect" and not str(args[0]).endswith("?mode=ro"):
        raise PermissionError("Read-only ledger required")
    if event in ("socket.bind", "socket.sendto", "subprocess.Popen", "os.system"):
        raise PermissionError
    if event == "http.client.send":
        client, body = args
        if client.host == "127.0.0.1" and client.port == 8765:
            pattern = (
                rb"GET /api/paper-basket/activity(?:\?cursor=[0-9]{1,20}-[0-9a-f]{12})? HTTP/1\.1"
            )
        elif client.host == "data.alpaca.markets" and client.port == 443:
            pattern = rb"GET /v2/stocks/(quotes|bars|quotes/latest)\?[^ ]+ HTTP/1\.1"
        else:
            raise PermissionError
        if not re.fullmatch(pattern, body.split(b"\r\n", 1)[0]):
            raise PermissionError


def now():
    return datetime.now(timezone.utc)


def load(path):
    return json.loads(path.read_bytes())


def scope():
    status = read_activity()
    if not status["running"] or status["stopping"] or not status["scoped"]:
        return None
    return active_account(DB, status["cursor"].split("-")[1])


def planned(day, observation):
    if observation.exists():
        return names_for(load(observation)["seed"])
    plan = load(VAR / "weekly-paper" / f"{day}.json")
    if plan["entry"] != day:
        raise ValueError
    adaptive = VAR / "weekly-paper" / "adaptive" / f"{day}.json"
    if adaptive.exists():
        extra = load(adaptive)
        if extra["entry"] == day:
            plan["picks"]["weekly_adaptive"] = extra["books"][extra["choice"]]
    return names_for(plan)


def record(account, day, opening, path):
    folder = OUT / fingerprint(account)
    file = folder / f"{day}.live.json"
    frames = load(file) if file.exists() else []
    market = MarketData()
    next_tick = 60 if not frames else 5 * (int(frames[-1]["second"] // 5) + 1)
    verify = (now() - opening).total_seconds() + 30
    while True:
        t = (now() - opening).total_seconds()
        if t >= 300 or paused():
            break
        if t < next_tick:
            time.sleep(min(2, next_tick - t))
            continue
        if t >= verify:
            if scope() != account:
                return
            verify = t + 20
        try:
            names = planned(day, path)
            start = now()
            frame = market.frame(names, opening, start)
            sec = (now() - opening).total_seconds()
            if sec >= 300 or paused():
                break
            if sec >= 60 and (not frames or sec > frames[-1]["second"]):
                frame.update(second=sec, requested=(start - opening).total_seconds())
                frames.append(frame)
                write(file, encode(frames))
                if path.exists():
                    publish(folder, load(path), actual(DB, account, day), frames, "live")
        except Exception:
            state("missed_poll", day)
        next_tick = max(next_tick + 5, 5 * (int((now() - opening).total_seconds() // 5) + 1))
    if frames and path.exists() and not paused() and scope() == account:
        publish(folder, load(path), actual(DB, account, day), frames, "provisional")


def paused():
    return (VAR / "weekly-observations" / "paused").exists()


def state(status, day):
    write(OUT / "status.json", encode(dict(status=status, day=day, at=now().isoformat())))


def loop():
    prior = None
    last = None
    while True:
        opening = None
        try:
            stamp = now()
            day = stamp.astimezone(NY).date().isoformat()
            hours = schedule("XNYS", int(day[:4])).get(day)
            if not hours or paused():
                if prior != day or paused():
                    state("paused" if paused() else "closed", day)
                    prior = day
                time.sleep(60)
                continue
            opening, closing = hours
            first = week_dates(day)[0]
            elapsed = (stamp - opening).total_seconds()
            until = (closing - stamp).total_seconds()
            if prior != day:
                state("armed", day)
                prior = day
            if day == first and 40 <= elapsed < 300:
                account = scope()
                if not account:
                    time.sleep(3)
                    continue
                path = VAR / "weekly-observations" / fingerprint(account) / f"{first}.json"
                state("observing", day)
                record(account, day, opening, path)
                state("waiting_for_audit", day)
                continue
            # Reuse the saved SIP audit and common daily closing marks. No market
            # requests after the verified IEX input cache is present.
            if elapsed >= 1260 and until >= -900:
                account = scope()
                if account:
                    path = VAR / "weekly-observations" / fingerprint(account) / f"{first}.json"
                    if path.exists() and load(path).get("audit"):
                        key = (account, path.stat().st_mtime_ns, day)
                        if key != last:
                            audited_run(VAR, account, path, Sources(OUT, now, time.sleep))
                            last = key
                            state("audited", first)
                    else:
                        state("waiting_for_audit" if path.exists() else "missing_plan", first)
            delay = 30 if 0 <= until <= 330 or 1260 <= elapsed <= 1800 else 180
            if day == first and elapsed < 40:
                delay = max(1, min(180, 40 - elapsed))
            time.sleep(delay)
        except Exception:
            state("retry", now().astimezone(NY).date().isoformat())
            time.sleep(5 if opening and 0 <= (now() - opening).total_seconds() < 300 else 90)


if __name__ == "__main__":
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
        raise SystemExit("Use -I -S -B")
    import platform

    platform.uname()
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / ".venv" / "Lib" / "site-packages")]
    sys.addaudithook(guard)
    from quantlab.ac_data import Sources
    from quantlab.calendars import schedule
    from quantlab.data.providers import NY
    from quantlab.fast_shadow import audited_run, names_for, publish
    from quantlab.monitor_paper import active_account, read_activity
    from quantlab.weekly_watch import MarketData, actual, encode, fingerprint, write
    from quantlab.worker_weekly import week_dates

    if sys.argv[1:] == ["--run"]:
        loop()
    elif sys.argv[1:] == ["--backfill"]:
        account = scope()
        if not account or paused():
            raise SystemExit("No active scoped observer")
        folder = VAR / "weekly-observations" / fingerprint(account)
        for day in ("2026-12-21", "2026-12-28"):
            output = audited_run(
                VAR, account, folder / f"{day}.json", Sources(OUT, now, time.sleep), True
            )
            print(
                day,
                {
                    key: output[key]
                    for key in ("paper", "control", "fast", "polls", "unchecked", "marked")
                },
            )
    else:
        raise SystemExit("Choose --run or --backfill")
