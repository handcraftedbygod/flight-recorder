"""Derive a process tree, file list, and network list from observed events."""

from __future__ import annotations

from dataclasses import dataclass, field

from flightrec.models import Event, Session

RUNTIME_MARKERS = (
    "/usr/",
    "/lib/",
    "/lib64/",
    "/etc/",
    "/proc/",
    "/sys/",
    "/dev/",
    "site-packages",
    "dist-packages",
    "__pycache__",
    ".pyc",
    "pyvenv.cfg",
    "locale-archive",
    "gconv-modules",
)


@dataclass
class ProcessNode:
    pid: int
    parent_pid: int | None
    label: str
    started_at: float | None = None
    exited_at: float | None = None
    exit_code: str | None = None
    children: list[ProcessNode] = field(default_factory=list)


@dataclass(frozen=True)
class FileTouch:
    path: str
    first_ts: float
    pid: int
    opens: int
    runtime: bool
    failed: bool


@dataclass(frozen=True)
class NetworkTouch:
    address: str
    first_ts: float
    pids: tuple[int, ...]
    syscalls: tuple[str, ...]


def is_runtime_path(path: str) -> bool:
    lowered = path.lower()
    return any(marker in lowered for marker in RUNTIME_MARKERS)


def process_tree(session: Session) -> list[ProcessNode]:
    nodes: dict[int, ProcessNode] = {}

    def node_for(pid: int) -> ProcessNode:
        if pid not in nodes:
            nodes[pid] = ProcessNode(pid=pid, parent_pid=None, label=f"pid {pid}")
        return nodes[pid]

    for event in session.events:
        current = node_for(event.pid)
        if current.started_at is None:
            current.started_at = event.ts
        if event.syscall in {"clone", "clone3", "fork", "vfork"} and event.child_pid:
            child = node_for(event.child_pid)
            child.parent_pid = event.pid
            if child.started_at is None:
                child.started_at = event.ts
        if event.syscall in {"execve", "execveat"} and event.path:
            current.label = event.summary.removeprefix("started ").strip() or event.path
        if event.kind == "exit":
            current.exited_at = event.ts
            current.exit_code = event.result

    roots: list[ProcessNode] = []
    for node in nodes.values():
        if node.parent_pid is not None and node.parent_pid in nodes:
            nodes[node.parent_pid].children.append(node)
        else:
            roots.append(node)

    def sort_tree(items: list[ProcessNode]) -> None:
        items.sort(key=lambda item: (item.started_at or 0.0, item.pid))
        for item in items:
            sort_tree(item.children)

    sort_tree(roots)
    return roots


def files_opened(session: Session) -> list[FileTouch]:
    order: list[str] = []
    counts: dict[str, int] = {}
    first: dict[str, Event] = {}
    failed: dict[str, bool] = {}
    for event in session.events:
        if event.kind != "file" or not event.path:
            continue
        path = event.path
        if path not in first:
            order.append(path)
            first[path] = event
            counts[path] = 0
            failed[path] = False
        counts[path] += 1
        if event.result.startswith("-1"):
            failed[path] = True
    touches: list[FileTouch] = []
    for path in order:
        event = first[path]
        touches.append(
            FileTouch(
                path=path,
                first_ts=event.ts,
                pid=event.pid,
                opens=counts[path],
                runtime=is_runtime_path(path),
                failed=failed[path],
            )
        )
    return touches


def network_touches(session: Session) -> list[NetworkTouch]:
    order: list[str] = []
    first: dict[str, Event] = {}
    calls: dict[str, list[str]] = {}
    pids: dict[str, list[int]] = {}
    for event in session.events:
        if event.kind != "network" or not event.address:
            continue
        address = event.address
        if address.endswith(":0"):
            continue
        if address not in first:
            order.append(address)
            first[address] = event
            calls[address] = []
            pids[address] = []
        if event.syscall not in calls[address]:
            calls[address].append(event.syscall)
        if event.pid not in pids[address]:
            pids[address].append(event.pid)
    return [
        NetworkTouch(
            address=address,
            first_ts=first[address].ts,
            pids=tuple(pids[address]),
            syscalls=tuple(calls[address]),
        )
        for address in order
    ]


def highlight_events(session: Session) -> list[Event]:
    """Events a reviewer can scan quickly: processes, network, workload files, exits."""

    chosen: list[Event] = []
    for event in session.events:
        if event.kind in {"process", "network", "exit"}:
            chosen.append(event)
            continue
        if event.kind == "file" and event.path and not is_runtime_path(event.path):
            chosen.append(event)
    return chosen
