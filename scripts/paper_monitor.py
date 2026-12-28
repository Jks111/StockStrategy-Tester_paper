"""Build the static paper interface or run its laptop-only publisher on Windows."""

import base64
import hashlib
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "quantlab" / "monitor" / "web"


def digest(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


def shell():
    html = (WEB / "index.html").read_text("utf-8")
    css = (WEB / "style.css").read_text("utf-8")
    js = (WEB / "app.js").read_text("utf-8")
    policy = (
        f"default-src 'none'; script-src 'sha256-{digest(js)}'; style-src 'sha256-{digest(css)}'; "
        "img-src 'self'; manifest-src 'self'; connect-src 'self'; worker-src 'none'; "
        "form-action 'none'; base-uri 'none'; object-src 'none'"
    )
    html = html.replace('<html lang="en">', '<html lang="en" data-paper-only>')
    html = html.replace(
        '<meta charset="utf-8">',
        '<meta charset="utf-8"><meta name="referrer" content="no-referrer">'
        f'<meta http-equiv="Content-Security-Policy" content="{policy}">',
    )
    html = html.replace('<link rel="stylesheet" href="/style.css">', f"<style>{css}</style>")
    html = html.replace('<script defer src="/app.js"></script>', "")
    return html.replace("</body>", f"<script>{js}</script></body>").encode()


def guard(event, args):
    # Guard against accidental extra requests. No browser input ever enters this process.
    if event == "open" and os.path.basename(str(args[0])).lower() == ".env":
        raise PermissionError
    if event == "socket.connect" and args[1] != ("127.0.0.1", 8765):
        raise PermissionError
    if event in ("socket.bind", "socket.sendto", "subprocess.Popen", "os.system"):
        raise PermissionError
    if event == "http.client.send" and not re.fullmatch(
        rb"GET /api/paper-basket/activity(?:\?cursor=[0-9]{1,20}-[0-9a-f]{12})? HTTP/1\.1",
        args[1].split(b"\r\n", 1)[0],
    ):
        raise PermissionError


def main():
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
        raise SystemExit("Use the project's Python with -I -S -B")
    mode = sys.argv[1:]
    if mode not in (["--stage"], ["--check"], ["--run"]):
        raise SystemExit("Choose --stage, --check or --run")
    for key in list(os.environ):
        if key.upper().startswith(("APCA_", "ALPACA_")):
            del os.environ[key]
    folder = Path(os.environ["LOCALAPPDATA"]) / "QuantLabMonitor"
    if not folder.is_absolute() or folder.resolve() != folder:
        raise SystemExit("Unexpected deployment path")
    path = folder / "snapshot.json"
    if mode == ["--stage"]:
        folder.mkdir(exist_ok=False)
        (folder / "index.html").write_bytes(shell())
        for name in ("icon.png", "manifest.webmanifest"):
            (folder / name).write_bytes((WEB / name).read_bytes())
        path.write_bytes(b"{}")
        return
    if not folder.is_dir() or path.resolve() != path:
        raise SystemExit("Check the staging directory")
    sys.addaudithook(guard)
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.append(str(ROOT / ".venv" / "Lib" / "site-packages"))
    from quantlab.monitor_paper import PaperReader, run

    reader = PaperReader(ROOT / "var" / "research.sqlite")
    if mode == ["--check"]:
        reader.sample()
        reader.sample()
        print("Two validated local reads. No output published.")
        return
    run(reader, path)


if __name__ == "__main__":
    main()
