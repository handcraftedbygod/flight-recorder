"""Command-line interface for the flight recorder."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from flightrec import __version__
from flightrec.record import RecorderError, record_command
from flightrec.session import load_session, save_session
from flightrec.timeline import render_text, write_html


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flightrec",
        description=(
            "Run a command under strace, record the processes it starts, the files "
            "it opens, and the network addresses it contacts, then replay that "
            "session as a timeline."
        ),
    )
    parser.add_argument("--version", action="version", version=f"flightrec {__version__}")
    sub = parser.add_subparsers(dest="action", required=True)

    run = sub.add_parser(
        "run",
        help="Record a command under strace.",
        usage="flightrec run [-h] [-o SESSION] [--html HTML] [--trace TRACE] -- COMMAND ...",
        description=(
            "Run COMMAND under strace, write a JSON session, and write an HTML timeline. "
            "Put -- before COMMAND when the command has flags."
        ),
    )
    run.add_argument(
        "-o",
        "--session",
        default="flightrec-session.json",
        help="Where to write the session JSON (default: flightrec-session.json).",
    )
    run.add_argument(
        "--html",
        default="flightrec-timeline.html",
        help="Where to write the HTML timeline (default: flightrec-timeline.html).",
    )
    run.add_argument(
        "--trace",
        help="Keep the raw strace log at this path.",
    )
    run.add_argument(
        "command",
        nargs=argparse.REMAINDER,
        metavar="COMMAND",
        help="Command to run. Use -- before the command if it has flags.",
    )

    replay = sub.add_parser(
        "replay",
        help="Replay a saved session as a timeline.",
        description="Print a saved session and optionally write the HTML timeline again.",
    )
    replay.add_argument("session", help="Session JSON written by `flightrec run`.")
    replay.add_argument(
        "--html",
        help="Write the HTML timeline to this path.",
    )
    return parser


def _command_from_remainder(remainder: list[str]) -> list[str]:
    if remainder and remainder[0] == "--":
        remainder = remainder[1:]
    return remainder


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.action == "run":
        command = _command_from_remainder(list(args.command))
        if not command:
            parser.error("run needs a command, for example: flightrec run -- python3 script.py")
        try:
            session = record_command(
                command,
                trace_path=Path(args.trace) if args.trace else None,
            )
        except RecorderError as exc:
            print(f"flightrec: {exc}", file=sys.stderr)
            return 1
        save_session(session, Path(args.session))
        write_html(session, Path(args.html))
        sys.stdout.write(render_text(session))
        print(f"session: {args.session}")
        print(f"timeline: {args.html}")
        return 0 if session.exit_code == 0 else session.exit_code

    session_path = Path(args.session)
    if not session_path.is_file():
        print(f"flightrec: session not found: {session_path}", file=sys.stderr)
        return 1
    session = load_session(session_path)
    sys.stdout.write(render_text(session))
    if args.html:
        write_html(session, Path(args.html))
        print(f"timeline: {args.html}")
    return 0
