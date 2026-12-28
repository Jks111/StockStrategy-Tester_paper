"""Fail-closed checks for a standalone Windows deployment and runtime tripwires."""

import os
import sys

# These are individual Windows access rights, not requests to perform a change.
# FILE_WRITE_DATA/ADD_FILE, APPEND_DATA/ADD_SUBDIRECTORY, WRITE_EA, WRITE_ATTRIBUTES,
# DELETE, WRITE_DAC, WRITE_OWNER. A directory can also grant FILE_DELETE_CHILD.
MODIFY = (0x2, 0x4, 0x10, 0x100, 0x10000, 0x40000, 0x80000)
DIRECTORY_MODIFY = (*MODIFY, 0x40)
READ_DATA = 0x1


def dedicated_user():
    if sys.platform != "win32":
        return False
    import ctypes as c

    login = c.create_unicode_buffer(512)
    host = c.create_unicode_buffer(256)
    if not c.windll.secur32.GetUserNameExW(2, login, c.byref(c.c_ulong(len(login)))):
        return False
    if not c.windll.kernel32.GetComputerNameW(host, c.byref(c.c_ulong(len(host)))):
        return False
    return (
        login.value.casefold() == (host.value + "\\QuantLabMonitor").casefold()
        and not c.windll.shell32.IsUserAnAdmin()
    )


def require_denied(path, rights):
    """Probe OPEN_EXISTING handles only. No create, truncate, delete, read or write."""
    import ctypes as c
    from ctypes import wintypes as w

    api = c.WinDLL("kernel32", use_last_error=True)
    open_existing = api.CreateFileW
    open_existing.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    open_existing.restype = w.HANDLE
    api.CloseHandle.argtypes = [w.HANDLE]
    for right in rights:
        handle = open_existing(str(path), right, 7, None, 3, 0x02000000, None)
        if handle != w.HANDLE(-1).value:
            api.CloseHandle(handle)
            raise PermissionError("Viewer has excess file permissions")
        # Fail on missing files, sharing violations and ambiguous errors.
        if c.get_last_error() != 5:
            raise PermissionError("Could not verify access denial")


def check_deployment(here, folder):
    if not dedicated_user():
        raise PermissionError("Use the dedicated non-elevated local QuantLabMonitor account")
    if any(k.upper().startswith(("APCA_", "ALPACA_")) for k in os.environ):
        raise PermissionError("Broker environment variables present")
    if (
        folder is None
        or not folder.is_absolute()
        or folder.drive.startswith("\\\\")
        or folder.parts[-2:] != ("var", "monitor")
        or folder.resolve(strict=True) != folder
    ):
        raise PermissionError("Expected the local var/monitor folder without links")
    root = folder.parent.parent
    if here.is_relative_to(root) or folder.is_relative_to(here):
        raise PermissionError("Install the viewer separately from the checkout")
    for directory in (root, folder.parent):
        require_denied(directory, (READ_DATA, *DIRECTORY_MODIFY))
    for directory in (here, here / "web", folder):
        require_denied(directory, DIRECTORY_MODIFY)
    for file in (
        here / "viewer.py",
        here / "contract.py",
        here / "guard.py",
        folder / "snapshot.json",
        *(here / "web").iterdir(),
    ):
        require_denied(file, MODIFY)


def runtime_policy(snapshot):
    """Catch accidental new side effects. Python audit hooks are not an OS sandbox."""
    allowed = str(snapshot) if snapshot else None

    def audit(event, args):
        if event == "open":
            path, mode, flags = args
            if (
                allowed is None
                or path != allowed
                or mode not in ("r", "rb")
                or flags & (os.O_WRONLY | os.O_RDWR | os.O_TRUNC | os.O_CREAT | os.O_APPEND)
            ):
                raise PermissionError("Viewer file access denied")
        elif event.startswith(
            ("subprocess.", "sqlite3.", "winreg.", "ctypes.", "os.")
        ) or event in (
            "socket.connect",
            "socket.bind",
            "socket.getaddrinfo",
            "socket.gethostbyname",
            "socket.sendto",
            "socket.sendmsg",
            "socket.gethostbyaddr",
            "socket.getnameinfo",
        ):
            raise PermissionError("Viewer operation denied")

    return audit


def guard_runtime(snapshot):
    # The listener and immutable static files have already been opened. Only the single
    # publisher output remains accessible to normal Python file operations.
    sys.addaudithook(runtime_policy(snapshot))
