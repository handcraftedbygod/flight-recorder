"""Parse a real strace log into process, file, and network events."""

from __future__ import annotations

import re
from pathlib import Path

from flightrec.models import Event, EventKind

LINE = re.compile(
    r"^(?P<pid>\d+)\s+(?P<ts>\d+\.\d+)\s+(?P<body>.*)$"
)
RESUMED = re.compile(r"^<\.\.\.\s+(?P<syscall>\w+)\s+resumed>(?P<rest>.*)$")
EXITED = re.compile(r"^\+\+\+\s+exited with (?P<code>-?\d+)\s+\+\+\+$")
SIGNAL = re.compile(r"^---\s+")
QUOTED = re.compile(r'"((?:\\.|[^"\\])*)"')
INET = re.compile(
    r'sin_addr=inet_addr\("(?P<host>[^"]+)"\).*?sin_port=htons\((?P<port>\d+)\)'
    r"|sin_port=htons\((?P<port2>\d+)\).*?sin_addr=inet_addr\(\"(?P<host2>[^\"]+)\"\)"
)
INET6 = re.compile(
    r'sin6_port=htons\((?P<port>\d+)\).*?inet_pton\(AF_INET6,\s*"(?P<host>[^"]+)"\)'
    r"|inet_pton\(AF_INET6,\s*\"(?P<host2>[^\"]+)\"\).*?sin6_port=htons\((?P<port2>\d+)\)"
)
UNIX = re.compile(r'sun_path="(?P<path>(?:\\.|[^"\\])*)"')
FD_PEER = re.compile(
    r"<(?:TCP|UDP|TCPv6|UDPv6):\[(?P<local>[^\]]+)->(?P<peer>[^\]]+)\]>"
)
FD_UNIX = re.compile(r"<UNIX(?:-[A-Z]+)?:\[(?P<path>[^\]]+)\]>")

PROCESS_CALLS = {"execve", "execveat", "clone", "clone3", "fork", "vfork"}
FILE_CALLS = {"open", "openat", "openat2", "creat"}
NETWORK_CALLS = {"connect", "accept", "accept4", "bind", "getsockname", "sendto", "socket"}


def _unescape(text: str) -> str:
    return bytes(text, "utf-8").decode("unicode_escape")


def _quoted_strings(text: str) -> list[str]:
    return [_unescape(match.group(1)) for match in QUOTED.finditer(text)]


def _result(body: str) -> str:
    if " = " not in body:
        return ""
    return body.rsplit(" = ", 1)[-1].strip()


def _syscall_name(body: str) -> str:
    name = body.split("(", 1)[0].strip()
    return name


def _file_path(syscall: str, body: str) -> str | None:
    strings = _quoted_strings(body)
    if syscall in {"open", "creat"} and strings:
        return strings[0]
    if syscall in {"openat", "openat2"} and strings:
        return strings[0]
    return strings[0] if strings else None


def _network_address(body: str) -> str | None:
    match = INET.search(body)
    if match:
        host = match.group("host") or match.group("host2")
        port = match.group("port") or match.group("port2")
        if host and port:
            return f"{host}:{port}"
    match = INET6.search(body)
    if match:
        host = match.group("host") or match.group("host2")
        port = match.group("port") or match.group("port2")
        if host and port:
            return f"[{host}]:{port}"
    match = UNIX.search(body)
    if match:
        return "unix:" + _unescape(match.group("path"))
    match = FD_PEER.search(body)
    if match:
        return match.group("peer")
    match = FD_UNIX.search(body)
    if match:
        path = match.group("path")
        if path and path != "":
            return "unix:" + path
    return None


def _kind(syscall: str) -> EventKind | None:
    if syscall in PROCESS_CALLS:
        return "process"
    if syscall in FILE_CALLS:
        return "file"
    if syscall in NETWORK_CALLS:
        return "network"
    return None


def _child_pid(syscall: str, result: str) -> int | None:
    if syscall not in {"clone", "clone3", "fork", "vfork"}:
        return None
    token = result.split()[0] if result else ""
    if token.isdigit():
        return int(token)
    return None


def _summary(syscall: str, kind: EventKind, path: str | None, address: str | None, body: str, child_pid: int | None) -> str:
    if syscall in {"execve", "execveat"}:
        strings = _quoted_strings(body)
        target = strings[0] if strings else path or "unknown"
        argv_src = body.split("/*", 1)[0]
        argv = _quoted_strings(argv_src)[1:]
        if argv:
            return "started " + " ".join(argv)
        return f"started {target}"
    if syscall in {"clone", "clone3", "fork", "vfork"}:
        if child_pid is not None:
            return f"spawned pid {child_pid}"
        return f"{syscall} child"
    if kind == "file":
        return f"opened {path or 'unknown path'}"
    if syscall == "socket":
        family = "socket"
        if "AF_INET6" in body:
            family = "IPv6 socket"
        elif "AF_INET" in body:
            family = "IPv4 socket"
        elif "AF_UNIX" in body:
            family = "Unix socket"
        return f"created {family}"
    if kind == "network":
        verb = {
            "connect": "connected to",
            "accept": "accepted",
            "accept4": "accepted",
            "bind": "bound",
            "getsockname": "local address",
            "sendto": "sent to",
        }.get(syscall, syscall)
        return f"{verb} {address or 'unknown address'}"
    return syscall


def _event_from_body(pid: int, ts: float, body: str, raw: str) -> Event | None:
    exit_match = EXITED.match(body)
    if exit_match:
        code = exit_match.group("code")
        return Event(
            ts=ts,
            pid=pid,
            kind="exit",
            syscall="exit",
            summary=f"pid {pid} exited with {code}",
            result=code,
            raw=raw,
        )
    if SIGNAL.match(body) or body.startswith("+++") or body.startswith("<..."):
        return None
    syscall = _syscall_name(body)
    kind = _kind(syscall)
    if kind is None:
        return None
    result = _result(body)
    path = _file_path(syscall, body) if kind == "file" or syscall in {"execve", "execveat"} else None
    if syscall in {"execve", "execveat"}:
        strings = _quoted_strings(body)
        path = strings[0] if strings else path
    address = _network_address(body) if kind == "network" else None
    child = _child_pid(syscall, result)
    return Event(
        ts=ts,
        pid=pid,
        kind=kind,
        syscall=syscall,
        summary=_summary(syscall, kind, path, address, body, child),
        result=result,
        raw=raw,
        path=path,
        address=address,
        child_pid=child,
    )


def parse_trace(text: str) -> list[Event]:
    """Parse strace text produced with ``-f -ttt -yy``."""

    pending: dict[int, tuple[float, str, str]] = {}
    events: list[Event] = []

    for raw_line in text.splitlines():
        line = raw_line.rstrip("\n")
        if not line.strip():
            continue
        match = LINE.match(line)
        if not match:
            continue
        pid = int(match.group("pid"))
        ts = float(match.group("ts"))
        body = match.group("body")

        resumed = RESUMED.match(body)
        if resumed:
            held = pending.pop(pid, None)
            if held is None:
                continue
            start_ts, start_body, start_raw = held
            merged_body = start_body.replace("<unfinished ...>", "").rstrip() + resumed.group("rest")
            merged_raw = start_raw + " | " + line
            event = _event_from_body(pid, start_ts, merged_body, merged_raw)
            if event is not None:
                events.append(event)
            continue

        if body.endswith("<unfinished ...>"):
            pending[pid] = (ts, body, line)
            continue

        event = _event_from_body(pid, ts, body, line)
        if event is not None:
            events.append(event)

    events.sort(key=lambda item: (item.ts, item.pid))
    return events


def parse_trace_file(path: Path) -> list[Event]:
    return parse_trace(path.read_text(encoding="utf-8", errors="replace"))
