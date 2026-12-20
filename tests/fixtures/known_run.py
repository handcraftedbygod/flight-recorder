#!/usr/bin/env python3
"""Known command for flight recorder tests.

Arguments:
  marker_file   path this process opens and writes
  host          local address to contact
  port          local TCP port to contact
  child_file    path the child process writes

The parent opens marker_file, starts `/bin/echo`, and connects to host:port.
"""

from __future__ import annotations

import socket
import subprocess
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    if len(argv) != 5:
        print(
            "usage: known_run.py MARKER_FILE HOST PORT CHILD_FILE",
            file=sys.stderr,
        )
        return 1
    marker = Path(argv[1])
    host = argv[2]
    port = int(argv[3])
    child_file = Path(argv[4])

    marker.write_text("opened-by-fixture\n", encoding="utf-8")
    marker.read_text(encoding="utf-8")

    subprocess.run(
        ["/bin/echo", "fixture-child"],
        check=True,
        stdout=child_file.open("w", encoding="utf-8"),
    )

    with socket.create_connection((host, port), timeout=3) as sock:
        sock.sendall(b"flightrec-fixture")
        sock.recv(16)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
