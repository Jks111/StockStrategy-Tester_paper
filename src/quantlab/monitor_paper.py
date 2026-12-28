"""Local-only publisher for an already running automatic paper worker. No listener."""

import hashlib
import http.client
import json
import os
import re
import tempfile
import time
from contextlib import closing
from datetime import datetime, timezone

from .monitor.contract import STATES, STEPS, encode, require
from .monitor_export import holdings, ledger, recent, stamp
from .weekly_outcomes import read_weekly


def read_activity(cursor=None):
    # Fixed loopback GET only. HTTPConnection neither uses proxies nor follows redirects.
    path = "/api/paper-basket/activity"
    if cursor:
        require(re.fullmatch(r"[0-9]{1,20}-[0-9a-f]{12}", cursor))
        path += "?cursor=" + cursor
    with closing(http.client.HTTPConnection("127.0.0.1", 8765, timeout=4)) as client:
        client.request("GET", path)
        with client.getresponse() as response:
            require(
                response.status == 200 and response.headers.get_content_type() == "application/json"
            )
            limit = 2 * 1024 * 1024
            body = response.read(limit + 1)
            require(len(body) <= limit)
            result = json.loads(body)
    require(re.fullmatch(r"[0-9]{1,20}-[0-9a-f]{12}", result["cursor"]))
    return result


def active_account(path, scope):
    # Match the worker_activity cursor locally. Never guess the latest account.
    with ledger(path, None) as db:
        candidates = db.execute("""
            SELECT DISTINCT account FROM paper_basket_orders
            UNION SELECT json_extract(context, '$.account') FROM
                (SELECT context FROM main.worker_journal ORDER BY id DESC LIMIT 100)
        """)
        found = [
            a
            for (a,) in candidates
            if isinstance(a, str) and a and hashlib.sha256(a.encode()).hexdigest()[:12] == scope
        ]
    require(len(found) == 1)
    return found[0]


class PaperReader:
    def __init__(self, path):
        self.path = path
        self.cursor = self.last_check = None

    def sample(self):
        started = datetime.now(timezone.utc).isoformat()
        status = read_activity(self.cursor)
        cursor = status["cursor"]
        scope = cursor.split("-")[1]
        if not self.cursor or self.cursor.split("-")[1] != scope or not status["running"]:
            self.last_check = None
        self.cursor = cursor
        state = status["gate"]["state"]
        if not status["running"]:
            state = "error" if state == "error" else "stopped"
        elif status["stopping"]:
            state = "stopping"
        check = status["check"]
        if not status["scoped"] or state == "starting":
            self.last_check = None
        elif check["finished"] and not check["failed"]:
            self.last_check = stamp(check["finished"])
        step = check["steps"][-1]["key"] if check["steps"] and not check["finished"] else None
        market = status["market"] or {}
        data = dict(
            version=1,
            demo=False,
            time=stamp(started),
            heartbeat=self.last_check,
            state=state if state in STATES else "unavailable",
            step=step if state == "checking" and step in STEPS else None,
            open=market.get("is_open", False),
            nextOpen=stamp(market.get("next_open")),
            nextClose=stamp(market.get("next_close")),
            lots=None,
            activity=[],
        )
        if status["scoped"] is True:
            account = active_account(self.path, scope)
            with ledger(self.path, account) as db:
                data["lots"] = holdings(db, account)
                data["activity"] = recent(db, account)
                weekly = read_weekly(db, account, self.path.parent)
                if weekly:
                    data["weekly"] = weekly
            # Refuse to mix sessions if the worker switched accounts during the read.
            after = read_activity(cursor)
            require(
                after["scoped"] is True
                and after["cursor"].split("-")[1] == scope
                and after["running"] == status["running"]
            )
        return encode(data)


def replace_file(path, body):
    # Temporary files are never mapped by Serve. Replace the whole file in one operation.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        try:
            out.write(body)
            out.close()
            os.replace(out.name, path)
        finally:
            if os.path.exists(out.name):
                os.unlink(out.name)


def publish_once(reader, path):
    try:
        body = reader.sample()
    except Exception:
        # Never pass exception details or the last account's data to the phone.
        body = b"{}"
    replace_file(path, body)
    return body != b"{}"


def run(reader, path):
    try:
        while True:
            try:
                publish_once(reader, path)
            except OSError:
                # A reader may briefly hold the file open on Windows.
                time.sleep(2)
                continue
            time.sleep(20)
    finally:
        replace_file(path, b"{}")
