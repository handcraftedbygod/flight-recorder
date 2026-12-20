from __future__ import annotations

from pathlib import Path

from flightrec.session import load_session
from flightrec.summary import files_opened, network_touches, process_tree

DEMO_DIR = Path(__file__).resolve().parents[1] / "examples" / "demo"


def test_committed_demo_session_is_a_real_recording() -> None:
    session_path = DEMO_DIR / "session.json"
    html_path = DEMO_DIR / "timeline.html"
    assert session_path.is_file()
    assert html_path.is_file()
    session = load_session(session_path)
    assert session.events
    assert session.observer.startswith("strace")
    tree = process_tree(session)
    assert tree
    labels: list[str] = []

    def collect(nodes: list) -> None:
        for node in nodes:
            labels.append(node.label)
            collect(node.children)

    collect(tree)
    assert any("demo_workload.py" in label for label in labels)
    assert any("demo_server.py" in label for label in labels)
    assert any("/bin/echo" in label for label in labels)
    files = files_opened(session)
    assert any(item.path.endswith("opened-by-demo.txt") for item in files)
    nets = network_touches(session)
    assert any(item.address.startswith("127.0.0.1:") for item in nets)
    html = html_path.read_text(encoding="utf-8")
    assert "Process tree" in html
    assert "opened-by-demo.txt" in html
    assert "127.0.0.1:" in html
