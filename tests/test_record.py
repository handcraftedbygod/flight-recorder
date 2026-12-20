from __future__ import annotations

import socket
import sys
import threading
from pathlib import Path

import pytest

from flightrec.cli import main
from flightrec.record import RecorderError, record_command
from flightrec.session import load_session
from flightrec.summary import files_opened, network_touches, process_tree
from flightrec.timeline import render_html, render_text

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "known_run.py"
FAIL_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "fail_run.py"


def _serve_once(ready: threading.Event, port_box: list[int]) -> None:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port_box.append(server.getsockname()[1])
    ready.set()
    conn, _addr = server.accept()
    data = conn.recv(64)
    if data:
        conn.sendall(b"ok")
    conn.close()
    server.close()


def test_record_observes_known_file_process_and_local_connection(tmp_path: Path) -> None:
    ready = threading.Event()
    port_box: list[int] = []
    thread = threading.Thread(target=_serve_once, args=(ready, port_box), daemon=True)
    thread.start()
    assert ready.wait(2)
    port = port_box[0]

    marker = tmp_path / "opened-by-fixture.txt"
    child_file = tmp_path / "child-output.txt"
    command = [
        sys.executable,
        str(FIXTURE),
        str(marker),
        "127.0.0.1",
        str(port),
        str(child_file),
    ]
    session = record_command(command, cwd=tmp_path)
    thread.join(timeout=3)

    assert session.exit_code == 0
    assert marker.read_text(encoding="utf-8") == "opened-by-fixture\n"
    assert "fixture-child" in child_file.read_text(encoding="utf-8")

    file_paths = [event.path or "" for event in session.events if event.kind == "file"]
    assert any(str(marker) in path or path.endswith("opened-by-fixture.txt") for path in file_paths)

    process_paths = [
        event.path or event.summary
        for event in session.events
        if event.kind == "process" and event.syscall in {"execve", "execveat"}
    ]
    assert any("/bin/echo" in item for item in process_paths)

    addresses = [event.address or "" for event in session.events if event.kind == "network"]
    expected = f"127.0.0.1:{port}"
    assert any(expected in address or address.endswith(f":{port}") for address in addresses)

    tree = process_tree(session)
    assert tree
    labels = []

    def collect(nodes: list) -> None:
        for node in nodes:
            labels.append(node.label)
            collect(node.children)

    collect(tree)
    assert any("/bin/echo" in label for label in labels)
    assert any(node.children for node in tree)

    html = render_html(session)
    assert "opened-by-fixture.txt" in html
    assert "/bin/echo" in html
    assert expected in html
    assert "Process tree" in html
    assert "does not invent events" in html
    text = render_text(session)
    assert "Process tree" in text
    assert expected in text


def test_cli_run_and_replay(tmp_path: Path) -> None:
    ready = threading.Event()
    port_box: list[int] = []
    thread = threading.Thread(target=_serve_once, args=(ready, port_box), daemon=True)
    thread.start()
    assert ready.wait(2)
    port = port_box[0]

    marker = tmp_path / "opened-by-fixture.txt"
    child_file = tmp_path / "child-output.txt"
    session_path = tmp_path / "session.json"
    html_path = tmp_path / "timeline.html"
    code = main(
        [
            "run",
            "-o",
            str(session_path),
            "--html",
            str(html_path),
            "--",
            sys.executable,
            str(FIXTURE),
            str(marker),
            "127.0.0.1",
            str(port),
            str(child_file),
        ]
    )
    thread.join(timeout=3)
    assert code == 0
    session = load_session(session_path)
    assert session.events
    html = html_path.read_text(encoding="utf-8")
    assert "Flight recorder" in html
    assert f"127.0.0.1:{port}" in html

    replay_html = tmp_path / "replay.html"
    replay_code = main(["replay", str(session_path), "--html", str(replay_html)])
    assert replay_code == 0
    assert replay_html.is_file()


def test_failed_command_is_recorded(tmp_path: Path) -> None:
    marker = tmp_path / "fail-marker.txt"
    session_path = tmp_path / "fail-session.json"
    html_path = tmp_path / "fail.html"
    code = main(
        [
            "run",
            "-o",
            str(session_path),
            "--html",
            str(html_path),
            "--",
            sys.executable,
            str(FAIL_FIXTURE),
            str(marker),
        ]
    )
    assert code == 7
    session = load_session(session_path)
    assert session.exit_code == 7
    assert marker.read_text(encoding="utf-8") == "fail-fixture\n"
    files = files_opened(session)
    assert any(item.path.endswith("fail-marker.txt") for item in files)
    html = html_path.read_text(encoding="utf-8")
    assert "exit 7" in html
    assert "failed" in html
    assert any(
        event.kind == "process" and event.path and "/bin/echo" in event.path
        for event in session.events
    )


def test_missing_command_reports_recorder_error(tmp_path: Path) -> None:
    with pytest.raises(RecorderError):
        record_command(["/no/such/flightrec-command"], cwd=tmp_path)
