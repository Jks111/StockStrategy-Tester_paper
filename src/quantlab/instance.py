"""Own a single local dashboard for each QuantLab state directory."""

import errno
import json
import os
import secrets
import time
from http.client import HTTPConnection, HTTPException


class InstanceInUse(OSError):
    def __init__(self, path):
        super().__init__(errno.EADDRINUSE, "QuantLab is already running for this workspace")
        self.path = path

    def running_port(self, timeout=5):
        """Only reuse a listener authenticated by the currently published instance ID."""
        deadline = time.monotonic() + timeout
        while True:
            try:
                # Byte zero is reserved for the OS lock, including on Windows.
                with self.path.open("rb", buffering=0) as stream:
                    stream.seek(1)
                    instance = json.loads(stream.read(512))
                port, expected = instance["port"], instance["id"]
                if not isinstance(port, int) or not 1 <= port <= 65535 or not isinstance(expected, str):
                    raise ValueError("Invalid instance record")
                probe = HTTPConnection("127.0.0.1", port, timeout=0.5)
                try:
                    probe.request("GET", "/api/health")
                    response = probe.getresponse()
                    if response.status == 200:
                        info = json.loads(response.read(1024))
                        if info.get("instance_id") == expected and info.get("status") == "ok":
                            return port
                finally:
                    probe.close()
            except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
                pass
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.1)


class InstanceLock:
    def __init__(self, root):
        path = root.resolve() / ".dashboard.lock"
        self.stream = os.fdopen(os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_BINARY", 0), 0o600),
                                "r+b", buffering=0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self.stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            self.close()
            if error.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise InstanceInUse(path) from error
            raise
        try:
            self.id = secrets.token_hex(16)
            self.stream.seek(1)
            self.stream.truncate()
        except BaseException:
            self.close()
            raise

    def publish(self, port):
        self.stream.seek(1)
        self.stream.write(json.dumps({"port": port, "id": self.id}).encode("ascii"))

    def close(self):
        self.stream.close()
