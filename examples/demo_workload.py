#!/usr/bin/env python3
"""Self-contained demo command.

Opens a known file, spawns a local TCP server child, connects to that child,
and starts `/bin/echo`. A reviewer can re-run this without an external service.
"""

from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT / "demo-work"
SERVER = ROOT / "demo_server.py"


def main() -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    note = WORK / "opened-by-demo.txt"
    port_file = WORK / "port.txt"
    ready_file = WORK / "ready.txt"
    child_out = WORK / "echo.txt"
    for path in (port_file, ready_file, child_out):
        if path.exists():
            path.unlink()

    note.write_text("flight recorder demo\n", encoding="utf-8")
    note.read_text(encoding="utf-8")

    server = subprocess.Popen(
        [sys.executable, str(SERVER), str(port_file), str(ready_file)]
    )
    deadline = time.time() + 3
    while time.time() < deadline and not ready_file.exists():
        time.sleep(0.02)
    if not ready_file.exists():
        server.kill()
        print("demo server did not become ready", file=sys.stderr)
        return 1

    port = int(port_file.read_text(encoding="utf-8").strip())
    with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
        sock.sendall(b"flightrec-demo")
        sock.recv(16)

    subprocess.run(
        ["/bin/echo", "demo-child"],
        check=True,
        stdout=child_out.open("w", encoding="utf-8"),
    )
    return server.wait(timeout=3)


if __name__ == "__main__":
    raise SystemExit(main())
