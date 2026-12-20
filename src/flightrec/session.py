"""Save and load a recorded session as JSON."""

from __future__ import annotations

import json
from pathlib import Path

from flightrec.models import Session


def save_session(session: Session, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(session.to_dict(), indent=2) + "\n", encoding="utf-8")


def load_session(path: Path) -> Session:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Session file is not an object: {path}")
    return Session.from_dict(payload)
