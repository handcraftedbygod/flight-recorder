"""Typed records for a recorded session."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

EventKind = Literal["process", "file", "network", "exit"]


@dataclass(frozen=True)
class Event:
    """One observed syscall, taken from a real strace log."""

    ts: float
    pid: int
    kind: EventKind
    syscall: str
    summary: str
    result: str
    raw: str
    path: str | None = None
    address: str | None = None
    child_pid: int | None = None


@dataclass
class Session:
    """A recorded command run and the events strace observed."""

    command: list[str]
    cwd: str
    started_at: float
    ended_at: float
    exit_code: int
    observer: str
    events: list[Event] = field(default_factory=list)
    trace_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["event_count"] = len(self.events)
        payload["counts"] = {
            "process": sum(1 for event in self.events if event.kind == "process"),
            "file": sum(1 for event in self.events if event.kind == "file"),
            "network": sum(1 for event in self.events if event.kind == "network"),
            "exit": sum(1 for event in self.events if event.kind == "exit"),
        }
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Session:
        events = [Event(**item) for item in payload.get("events", [])]
        return cls(
            command=list(payload["command"]),
            cwd=str(payload["cwd"]),
            started_at=float(payload["started_at"]),
            ended_at=float(payload["ended_at"]),
            exit_code=int(payload["exit_code"]),
            observer=str(payload["observer"]),
            events=events,
            trace_path=payload.get("trace_path"),
        )
