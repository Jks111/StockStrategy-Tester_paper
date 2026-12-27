"""Independent static viewer. Launch with isolated Python, never inside the dashboard."""

import argparse
import json
import re
import socket
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __package__:
    from .contract import LIMIT, encode
else:
    sys.path.insert(0, str(HERE))
    from contract import LIMIT, encode

FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/sw.js": ("sw.js", "text/javascript; charset=utf-8"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/icon.png": ("icon.png", "image/png"),
}
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "worker-src 'self'; connect-src 'self'; manifest-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'"
)


def read_snapshot(folder):
    path = folder / "snapshot.json"
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("Unsafe snapshot path")
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("Oversized snapshot")
    data = json.loads(raw)
    if data["demo"] is not False:
        raise ValueError("Unexpected demo")
    return encode(data)


class Viewer(HTTPServer):
    allow_reuse_address = False

    def __init__(self, port, *, folder=None, hostname=None, login=None, demo=None):
        if demo is None:
            if not hostname or not re.fullmatch(r"[a-z0-9-]+\.[a-z0-9-]+\.ts\.net", hostname):
                raise ValueError("Expected the dedicated Serve hostname")
            if not login or not login.isascii() or not login.isprintable():
                raise ValueError("Expected a Tailscale login")
            if not folder or not folder.is_absolute() or folder.resolve(strict=True) != folder:
                raise ValueError("Expected the absolute snapshot directory, without links")
        elif any(x is not None for x in (folder, hostname, login)):
            raise ValueError("Demo cannot read a snapshot")
        self.assets = {
            url: (mime, (HERE / "web" / file).read_bytes()) for url, (file, mime) in FILES.items()
        }
        self.folder, self.login, self.demo = folder, login, demo
        super().__init__(("127.0.0.1", port), Handler)
        self.host = hostname or f"127.0.0.1:{self.server_port}"
        self.origin = ("https://" if hostname else "http://") + self.host

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        # Never log headers, bodies, data or credentials.
        pass


class Handler(BaseHTTPRequestHandler):
    timeout = 3

    def log_message(self, *args):
        pass

    def respond(self, code, body=b"", mime="text/plain"):
        self.close_connection = True
        self.send_response_only(code)
        for key, value in {
            "Content-Type": mime,
            "Content-Length": str(len(body)),
            "Connection": "close",
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": CSP,
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        }.items():
            self.send_header(key, value)
        if code == 405:
            self.send_header("Allow", "GET, HEAD")
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(body)

    def send_error(self, code, message=None, explain=None):
        self.respond(405 if code == 501 else code)

    def do_GET(self):
        server, h = self.server, self.headers
        if (
            h.get_all("Host") != [server.host]
            or (server.login and h.get_all("Tailscale-User-Login") != [server.login])
            or ("Origin" in h and h.get_all("Origin") != [server.origin])
            or h.get("Sec-Fetch-Site", "none") not in ("none", "same-origin")
        ):
            return self.respond(403)
        if (
            "Transfer-Encoding" in h
            or "Expect" in h
            or h.get_all("Content-Length", ["0"]) != ["0"]
            or self.requestline.split()[1] != self.path
        ):
            return self.respond(400)
        if self.path in server.assets:
            mime, body = server.assets[self.path]
            return self.respond(200, body, mime)
        if self.path != "/snapshot.json":
            return self.respond(404)
        try:
            if server.demo:
                data = server.demo()
                if data["demo"] is not True:
                    raise ValueError("Expected demo")
                body = encode(data)
            else:
                body = read_snapshot(server.folder)
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            OverflowError,
            RecursionError,
            RuntimeError,
        ):
            return self.respond(503)
        self.respond(200, body, "application/json")

    do_HEAD = do_GET


def main():
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
        raise SystemExit("Use isolated Python with -I -S -B")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Loopback only, fictional data")
    parser.add_argument("--port", type=int, default=18765)
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--hostname")
    parser.add_argument("--login")
    args = parser.parse_args()
    demo = None
    if args.demo:
        from demo import example

        demo = example
    with Viewer(
        args.port, folder=args.folder, hostname=args.hostname, login=args.login, demo=demo
    ) as server:
        print(f"Monitor listening on loopback port {server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
