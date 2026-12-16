"""Offline guard for a full-suite run in a temp copy (main session helper; lives in /tmp, never committed).

Load with `-p nonet_plugin` (the file must sit in the pytest rootdir / cwd, which `python -m pytest`
puts on sys.path). It replaces every socket connect path -- socket.socket.connect / connect_ex,
socket.create_connection, socket.getaddrinfo -- with a function that raises OSError, self-tests at
import time and refuses to run if the guard is not effective, and prints the number of blocked
attempts at exit.
"""
from __future__ import annotations

import atexit
import socket
import sys

_blocked = {"n": 0}
_refuse_marker = "TA_NONET_GUARD: network access blocked in offline test run"


def _refuse(*args, **kwargs):
    _blocked["n"] += 1
    raise OSError(_refuse_marker)


def install() -> None:
    socket.socket.connect = _refuse
    socket.socket.connect_ex = _refuse
    socket.create_connection = _refuse
    socket.getaddrinfo = _refuse


def _selftest() -> None:
    assert socket.socket.connect is _refuse, "socket.socket.connect not replaced"
    assert socket.socket.connect_ex is _refuse, "socket.socket.connect_ex not replaced"
    assert socket.create_connection is _refuse, "socket.create_connection not replaced"
    assert socket.getaddrinfo is _refuse, "socket.getaddrinfo not replaced"
    # Loopback literal only: never a hostname, so a broken guard cannot trigger a DNS query.
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1)
    try:
        s.connect(("127.0.0.1", 1))
    except OSError as exc:
        assert _refuse_marker in str(exc), f"guard not effective on socket.connect: {exc!r}"
    else:
        raise SystemExit("TA_NONET_GUARD: loopback connect went through; guard not effective")
    finally:
        s.close()
    try:
        socket.create_connection(("127.0.0.1", 1), timeout=1)
    except OSError as exc:
        assert _refuse_marker in str(exc), f"guard not effective on create_connection: {exc!r}"
    else:
        raise SystemExit("TA_NONET_GUARD: create_connection went through; guard not effective")
    try:
        socket.socket.connect_ex(s, ("127.0.0.1", 1))  # closed socket: the guard must fire first
    except OSError as exc:
        assert _refuse_marker in str(exc), f"guard not effective on connect_ex: {exc!r}"
    else:
        raise SystemExit("TA_NONET_GUARD: connect_ex went through; guard not effective")
    _blocked["n"] = 0  # the self-test attempts do not count


install()
_selftest()
print("TA_NONET_GUARD: effective (connect, connect_ex, create_connection, getaddrinfo replaced)", file=sys.stderr)


@atexit.register
def _report() -> None:
    print(f"TA_NONET_GUARD: blocked attempts = {_blocked['n']}", file=sys.stderr)
