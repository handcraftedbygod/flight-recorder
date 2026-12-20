#!/usr/bin/env python3
"""Fixture that opens a file, starts a child, then exits non-zero."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: fail_run.py MARKER", file=sys.stderr)
        return 1
    marker = Path(argv[1])
    marker.write_text("fail-fixture\n", encoding="utf-8")
    subprocess.run(["/bin/echo", "before-fail"], check=True)
    return 7


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
