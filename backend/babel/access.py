"""Who may talk to Babel.

By default the server only listens on 127.0.0.1, so only this laptop can reach it. With
`run.py --lan` it also listens on the Wi-Fi network (for the phone share extension). Then
every request that doesn't come from this laptop must carry the share code:

    Authorization: Bearer <code>

The code comes from BABEL_SHARE_CODE, or is generated once and kept in <data>/share-code.txt.
"""

from __future__ import annotations

import os
import secrets
import socket
from pathlib import Path

LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def is_local(host: str | None) -> bool:
    return bool(host) and (host in LOOPBACK or host.startswith("127.") or host == "::ffff:127.0.0.1")


def share_code(data_dir: Path) -> str:
    env = os.environ.get("BABEL_SHARE_CODE", "").strip()
    if env:
        return env
    path = data_dir / "share-code.txt"
    if path.exists():
        code = path.read_text(encoding="utf-8").strip()
        if code:
            return code
    # Short enough to type into a phone, long enough that guessing it on a shared network is hopeless.
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    code = "-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(3))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code, encoding="utf-8")
    return code


def code_ok(header: str | None, code: str) -> bool:
    if not header:
        return False
    given = header.removeprefix("Bearer ").strip()
    return secrets.compare_digest(given.encode(), code.encode())


def lan_addresses() -> list[str]:
    """IPv4 addresses this laptop can be reached on (best effort)."""
    found: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.add(info[4][0])
    except OSError:
        pass
    try:  # the address of the interface that has the default route
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no packet is sent for UDP connect
            found.add(s.getsockname()[0])
    except OSError:
        pass
    return sorted(a for a in found if not a.startswith("127.") and not a.startswith("169.254."))
