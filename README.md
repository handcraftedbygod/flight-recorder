# flight-recorder

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
![Platform: Linux](https://img.shields.io/badge/platform-Linux%20(strace)-lightgrey)
![Zero dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)

**Run any Linux command under `strace`, record every child process, opened file, and network endpoint it actually touches, and replay the session as a readable CLI summary or self-contained HTML timeline.**

![Animated demo of flightrec replaying a recorded strace session showing the process tree, network addresses, workload files opened, and chronological event timeline](docs/assets/demo.gif)

---

## Quickstart

Requires **Linux**, **Python 3.11+**, and `strace` on `PATH` (`sudo apt-get install strace`). Zero Python runtime dependencies.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 1. Record a command and generate a JSON session + HTML timeline
flightrec run -o session.json --html timeline.html -- python3 examples/demo_workload.py

# 2. Replay the committed demo session right away (no strace needed for replay)
flightrec replay examples/demo/session.json --html /tmp/demo-replay.html
```

---

## What it captures

| Signal | Details |
| --- | --- |
| **Process tree** | Follows child processes via `strace -f`, linking `clone`/`fork` PIDs to `execve` commands and exit codes (including non-zero exits). |
| **Network contacts** | Captures IPv4, IPv6, and Unix socket endpoints from `connect`, `bind`, `getsockname`, `accept4`, and `sendto`. |
| **File opens** | Separates workload files from noisy interpreter/shared-library opens (which stay preserved in the JSON session and under an HTML fold). |
| **Chronological timeline** | Emits millisecond-offset events across all PIDs in stdout and in a single self-contained HTML page. |

Every event comes directly from the observed `strace` run — nothing is mocked or inferred.

---

## Usage

```bash
# Basic recording (-- separates flightrec flags from the target command)
flightrec run -- python3 script.py

# Save JSON session, HTML timeline, and raw strace log for verification
flightrec run \
  -o examples/demo/session.json \
  --html examples/demo/timeline.html \
  --trace examples/demo/trace.strace \
  -- python3 examples/demo_workload.py

# Replay a previously recorded session without re-running the workload
flightrec replay examples/demo/session.json --html timeline.html
```

The repository includes a complete pre-recorded run under `examples/demo/`:
- [`examples/demo/session.json`](examples/demo/session.json) — structured session data
- [`examples/demo/timeline.html`](examples/demo/timeline.html) — self-contained HTML timeline
- [`examples/demo/trace.strace`](examples/demo/trace.strace) — raw `strace -f -ttt -yy` output

---

## Architecture

```
src/flightrec/
├── cli.py        # run and replay subcommands
├── record.py     # invokes strace -f -ttt -yy around the target command
├── parse.py      # stitches unfinished/resumed syscalls into typed events
├── summary.py    # builds process tree, unique files, and unique addresses
├── session.py    # JSON serialization and loading
├── timeline.py   # terminal and self-contained HTML replay renderers
└── models.py     # Session and Event dataclasses
```

### Scope & limits

- **Linux only** — relies on `strace` and `ptrace` permission.
- **Syscall-level view** — failed `open` calls appear with their errno; network payloads are not decoded.
- **Recorder, not a sandbox** — it observes one execution and replays what happened.

---

## Development

Integration tests execute real fixture workloads under `strace` (no mocked observer):

```bash
pytest
```

## License

MIT. See [LICENSE](LICENSE).
