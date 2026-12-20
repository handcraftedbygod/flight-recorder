#!/usr/bin/env python3
"""Child process for the demo: bind a local port, accept one connection, reply."""

from __future__ import annotations

import socket
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: demo_server.py PORT_FILE READY_FILE", file=sys.stderr)
        return 1
    port_file = Path(argv[1])
    ready_file = Path(argv[2])
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port_file.write_text(str(server.getsockname()[1]), encoding="utf-8")
    ready_file.write_text("ready\n", encoding="utf-8")
    conn, _addr = server.accept()
    payload = conn.recv(64)
    if payload:
        conn.sendall(b"pong")
    conn.close()
    server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
