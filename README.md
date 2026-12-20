# Flight recorder

Flight recorder runs a command under `strace`, records the processes it starts, the files it opens, and the network addresses it contacts, then replays that session as a timeline a reviewer can open in about a minute.

Every event comes from the observed run. The tool does not invent syscalls.

## Demo

From the repository root, after setup:

```bash
PYTHONNOUSERSITE=1 PYTHONPATH=src python3 -m flightrec run \
  -o examples/demo/session.json \
  --html examples/demo/timeline.html \
  --trace examples/demo/trace.strace \
  -- python3 examples/demo_workload.py
```

That command is what produced the committed files:

- [`examples/demo/session.json`](examples/demo/session.json) - the recorded session
- [`examples/demo/timeline.html`](examples/demo/timeline.html) - the HTML timeline from that session
- [`examples/demo/trace.strace`](examples/demo/trace.strace) - the raw strace log from that run

Open `examples/demo/timeline.html` in a browser. In the committed recording you will see:

1. **Process tree** - pid 11733 `python3 examples/demo_workload.py`, child pid 11737 running `examples/demo_server.py`, child pid 11750 `/bin/echo demo-child`. All three exited 0.
2. **Network addresses** - `127.0.0.1:43499` (the demo server after `getsockname`, then the parent's `connect`) and `127.0.0.1:59750` (the accepted client peer).
3. **Files opened** - `examples/demo-work/opened-by-demo.txt`, `port.txt`, `ready.txt`, and `echo.txt`. Interpreter and library opens sit under a fold.
4. **Timeline** - spawn, connect, file open, and exit events in time order, from 0 ms through about 110 ms.

A fresh run keeps that shape. PIDs, the ephemeral ports, and absolute path prefixes change.

Replay the committed session without running the workload again:

```bash
PYTHONPATH=src python3 -m flightrec replay examples/demo/session.json --html /tmp/demo-replay.html
```

## What it does

1. Starts the given command under `strace -f -ttt -yy`.
2. Follows child processes.
3. Parses the trace for process starts, file opens, and network contacts.
4. Writes a JSON session and a self-contained HTML timeline.

A command that exits non-zero is still recorded. The session stores that exit code, and `flightrec run` returns it. A command that spawns children is followed with `strace -f`, so the tree includes those children.

## Setup

Python 3.11 or newer, and `strace` on `PATH`.

On Debian or Ubuntu:

```bash
sudo apt-get install strace
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

CLI help:

```bash
flightrec --help
flightrec run --help
flightrec replay --help
```

Without installing the console script:

```bash
PYTHONPATH=src python3 -m flightrec --help
```

## Usage

```bash
flightrec run -- python3 script.py
flightrec run -o session.json --html timeline.html -- ls -la
flightrec replay session.json --html timeline.html
```

`--` separates recorder flags from the command. Keep the raw strace log when you want to check a row against the observer output:

```bash
flightrec run --trace run.strace --html timeline.html -- python3 script.py
```

## Tests

```bash
pytest
```

Fixtures:

| Fixture | What it does |
| --- | --- |
| `tests/fixtures/known_run.py` | Opens a known file, starts `/bin/echo`, connects to a local TCP port the test binds |
| `tests/fixtures/fail_run.py` | Opens a file, starts `/bin/echo`, exits 7 |
| `examples/demo_workload.py` | Self-contained demo: file open, server child, local connect, `/bin/echo` |

Integration tests run those commands under real `strace`. They do not stub the observer.

## Architecture

```
src/flightrec/
  cli.py        run and replay commands
  record.py     invoke strace around the target command
  parse.py      turn the strace log into typed events
  summary.py    process tree, unique files, unique addresses
  session.py    JSON save and load
  timeline.py   text and HTML replay
  models.py     Session and Event records
```

`record.py` is the only module that starts the target. It runs `strace`, then hands the log to `parse.py`. The parser stitches `<unfinished ...>` / `resumed` pairs, reads paths from quoted open arguments, and reads IPv4, IPv6, and Unix addresses from `connect` and related calls.

`summary.py` builds the process tree from `clone`/`fork` child PIDs and later `execve` lines. The HTML page leads with that tree, the network list, and workload files, then a time-ordered highlight table. The full observed log, including runtime opens, stays in the session and under a fold.

## Limits

- Linux only. The observer is `strace`.
- The recorder sees syscalls, not library intent. A failed `open` still appears, with the errno in the result.
- Tracing Python records interpreter and library opens as well as the script's own files. Those paths are real; the timeline groups them so the workload stays readable.
- `clone` children that never `execve` still appear in the tree as `pid N`.
- Network rows show addresses present in the syscall arguments or fd annotations. Payloads are not decoded.
- `strace` needs permission to ptrace the target.
- The timeline is a replay of one run. It is not a sandbox.

## License

MIT. See [LICENSE](LICENSE).
