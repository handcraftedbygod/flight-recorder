"""Text and HTML timelines built from a recorded session."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from pathlib import Path

from flightrec.models import Event, Session
from flightrec.summary import (
    FileTouch,
    NetworkTouch,
    ProcessNode,
    files_opened,
    highlight_events,
    network_touches,
    process_tree,
)


def _fmt_ts(ts: float) -> str:
    moment = datetime.fromtimestamp(ts, tz=timezone.utc)
    return moment.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] + " UTC"


def _offset(ts: float, origin: float) -> str:
    return f"{(ts - origin) * 1000.0:.1f} ms"


def _walk_tree(nodes: list[ProcessNode], prefix: str = "") -> list[str]:
    lines: list[str] = []
    for index, node in enumerate(nodes):
        last = index == len(nodes) - 1
        branch = "└─ " if last else "├─ "
        exit_bit = f"  exit {node.exit_code}" if node.exit_code is not None else ""
        lines.append(f"{prefix}{branch}pid {node.pid}  {node.label}{exit_bit}")
        extension = "   " if last else "│  "
        lines.extend(_walk_tree(node.children, prefix + extension))
    return lines


def render_text(session: Session) -> str:
    origin = session.events[0].ts if session.events else session.started_at
    command = " ".join(session.command)
    files = files_opened(session)
    workload = [item for item in files if not item.runtime]
    runtime = [item for item in files if item.runtime]
    nets = network_touches(session)
    tree = process_tree(session)

    lines = [
        "Flight recorder session",
        f"Command:  {command}",
        f"cwd:      {session.cwd}",
        f"Observer: {session.observer}",
        f"Exit:     {session.exit_code}",
        f"Events:   {len(session.events)}",
        "",
        "Process tree",
    ]
    tree_lines = _walk_tree(tree)
    lines.extend(f"  {line}" for line in tree_lines) if tree_lines else lines.append("  (none)")

    lines.extend(["", "Network addresses"])
    if nets:
        for item in nets:
            lines.append(
                f"  {_offset(item.first_ts, origin):>10}  pid {','.join(str(pid) for pid in item.pids)}  {item.address}  ({', '.join(item.syscalls)})"
            )
    else:
        lines.append("  (none)")

    lines.extend(["", "Files opened (workload)"])
    if workload:
        for item in workload:
            fail = "  FAILED" if item.failed else ""
            lines.append(
                f"  {_offset(item.first_ts, origin):>10}  pid {item.pid}  {item.path}  x{item.opens}{fail}"
            )
    else:
        lines.append("  (none)")
    lines.append(f"  ({len(runtime)} runtime/library paths omitted here; they stay in the session JSON)")

    lines.extend(["", "Timeline (process, network, workload files, exits)"])
    highlights = highlight_events(session)
    if not highlights:
        lines.append("  (no matching syscalls were observed)")
    for event in highlights:
        lines.append(
            f"  {_offset(event.ts, origin):>10}  pid {event.pid:<6}  {event.kind:<8}  {event.summary}"
        )
    lines.append("")
    return "\n".join(lines)


def _event_row(event: Event, origin: float) -> str:
    detail_bits = []
    if event.path:
        detail_bits.append(event.path)
    if event.address:
        detail_bits.append(event.address)
    if event.result:
        detail_bits.append(f"= {event.result}")
        detail = " - ".join(detail_bits)
    return (
        f'<tr class="event {html.escape(event.kind)}" data-kind="{html.escape(event.kind)}">'
        f"<td>{html.escape(_offset(event.ts, origin))}</td>"
        f"<td>{html.escape(_fmt_ts(event.ts))}</td>"
        f"<td>{event.pid}</td>"
        f"<td>{html.escape(event.kind)}</td>"
        f"<td>{html.escape(event.syscall)}</td>"
        f"<td>{html.escape(event.summary)}</td>"
        f"<td><code>{html.escape(detail)}</code></td>"
        "</tr>"
    )


def _tree_html(nodes: list[ProcessNode]) -> str:
    if not nodes:
        return "<p>No processes observed.</p>"

    def render(items: list[ProcessNode]) -> str:
        parts = ["<ul>"]
        for node in items:
            exit_bit = (
                f' <span class="muted">exit {html.escape(node.exit_code)}</span>'
                if node.exit_code is not None
                else ""
            )
            parts.append(
                "<li>"
                f"<code>pid {node.pid}</code> {html.escape(node.label)}{exit_bit}"
                f"{render(node.children) if node.children else ''}"
                "</li>"
            )
        parts.append("</ul>")
        return "".join(parts)

    return '<div class="tree">' + render(nodes) + "</div>"


def _file_list(items: list[FileTouch], origin: float) -> str:
    if not items:
        return "<p>None.</p>"
    rows = []
    for item in items:
        flag = " failed" if item.failed else ""
        rows.append(
            "<li>"
            f"<span class=\"muted\">{html.escape(_offset(item.first_ts, origin))}</span> "
            f"<code>{html.escape(item.path)}</code> "
            f"<span class=\"muted\">pid {item.pid} - {item.opens} open(s){flag}</span>"
            "</li>"
        )
    return "<ul class=\"plain\">" + "".join(rows) + "</ul>"


def _net_list(items: list[NetworkTouch], origin: float) -> str:
    if not items:
        return "<p>None.</p>"
    rows = []
    for item in items:
        rows.append(
            "<li>"
            f"<span class=\"muted\">{html.escape(_offset(item.first_ts, origin))}</span> "
            f"<code>{html.escape(item.address)}</code> "
            f"<span class=\"muted\">pid {html.escape(', '.join(str(pid) for pid in item.pids))} - {html.escape(', '.join(item.syscalls))}</span>"
            "</li>"
        )
    return "<ul class=\"plain\">" + "".join(rows) + "</ul>"


def render_html(session: Session) -> str:
    origin = session.events[0].ts if session.events else session.started_at
    files = files_opened(session)
    workload = [item for item in files if not item.runtime]
    runtime = [item for item in files if item.runtime]
    highlights = highlight_events(session)
    highlight_rows = "\n".join(_event_row(event, origin) for event in highlights)
    if not highlight_rows:
        highlight_rows = '<tr><td colspan="7">No matching syscalls were observed.</td></tr>'
    all_rows = "\n".join(_event_row(event, origin) for event in session.events)
    if not all_rows:
        all_rows = '<tr><td colspan="7">No matching syscalls were observed.</td></tr>'
    counts = session.to_dict()["counts"]
    command = html.escape(" ".join(session.command))
    status = f"failed, exit {session.exit_code}" if session.exit_code != 0 else "exit 0"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Flight recorder - {command}</title>
  <style>
    :root {{
      --bg: #f4f1ea;
      --ink: #1b1914;
      --muted: #5e584c;
      --card: #fffdf8;
      --line: #d8d0c2;
      --process: #1f4e79;
      --file: #3d5a2a;
      --network: #8a3b12;
      --exit: #5e584c;
      --fail: #8a1f1f;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font: 16px/1.45 "Iowan Old Style", Palatino, Georgia, serif;
      color: var(--ink);
      background: var(--bg);
    }}
    main {{ max-width: 1180px; margin: 0 auto; padding: 2.2rem 1.2rem 3.5rem; }}
    h1 {{ margin: 0 0 0.3rem; font-size: 2rem; }}
    h2 {{ margin: 0 0 0.7rem; font-size: 1.15rem; }}
    p.lead {{ color: var(--muted); margin-top: 0; }}
    .card {{
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 10px;
      padding: 1rem 1.1rem;
      margin: 1rem 0;
    }}
    .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }}
    @media (max-width: 860px) {{ .grid {{ grid-template-columns: 1fr; }} }}
    dl {{ display: grid; grid-template-columns: 8rem 1fr; gap: 0.3rem 1rem; margin: 0; }}
    dt {{ color: var(--muted); }}
    dd {{ margin: 0; }}
    .status {{ font-weight: 700; }}
    .status.fail {{ color: var(--fail); }}
    .muted {{ color: var(--muted); }}
    .tree ul {{ list-style: none; padding-left: 1.1rem; margin: 0.2rem 0; }}
    .tree > ul {{ padding-left: 0; }}
    ul.plain {{ padding-left: 1.1rem; }}
    .filters {{ display: flex; gap: 0.5rem; flex-wrap: wrap; margin-bottom: 0.8rem; }}
    button {{
      font: 600 0.85rem/1 ui-sans-serif, system-ui, sans-serif;
      border: 1px solid var(--line);
      background: #fff;
      border-radius: 999px;
      padding: 0.4rem 0.75rem;
      cursor: pointer;
    }}
    button.active {{ border-color: var(--ink); }}
    table {{ width: 100%; border-collapse: collapse; font: 0.88rem/1.35 ui-sans-serif, system-ui, sans-serif; }}
    th, td {{ border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; padding: 0.4rem 0.35rem; }}
    th {{ color: var(--muted); }}
    tr.process td:nth-child(4) {{ color: var(--process); font-weight: 600; }}
    tr.file td:nth-child(4) {{ color: var(--file); font-weight: 600; }}
    tr.network td:nth-child(4) {{ color: var(--network); font-weight: 600; }}
    tr.exit td:nth-child(4) {{ color: var(--exit); font-weight: 600; }}
    code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 0.86em; }}
    details {{ margin-top: 0.6rem; }}
    footer {{ color: var(--muted); margin-top: 1.2rem; }}
  </style>
</head>
<body>
  <main>
    <h1>Flight recorder</h1>
    <p class="lead">One-minute read: process tree, files opened, and network addresses, then the same facts in time order.</p>
    <section class="card">
      <dl>
        <dt>Command</dt><dd><code>{command}</code></dd>
        <dt>Working dir</dt><dd><code>{html.escape(session.cwd)}</code></dd>
        <dt>Observer</dt><dd>{html.escape(session.observer)}</dd>
        <dt>Result</dt><dd class="status {"fail" if session.exit_code else ""}">{html.escape(status)}</dd>
        <dt>Events</dt><dd>{len(session.events)} - process {counts["process"]} - file {counts["file"]} - network {counts["network"]} - exit {counts["exit"]}</dd>
      </dl>
    </section>
    <section class="card">
      <h2>Process tree</h2>
      {_tree_html(process_tree(session))}
    </section>
    <div class="grid">
      <section class="card">
        <h2>Network addresses</h2>
        {_net_list(network_touches(session), origin)}
      </section>
      <section class="card">
        <h2>Files opened</h2>
        <p class="muted">Workload paths first. Interpreter and library opens are listed under the fold.</p>
        {_file_list(workload, origin)}
        <details>
          <summary>{len(runtime)} runtime and library paths</summary>
          {_file_list(runtime, origin)}
        </details>
      </section>
    </div>
    <section class="card">
      <h2>Timeline</h2>
      <p class="muted">Process, network, workload file, and exit events in time order.</p>
      <div class="filters">
        <button class="active" data-filter="all" data-table="highlight">All</button>
        <button data-filter="process" data-table="highlight">Process</button>
        <button data-filter="file" data-table="highlight">File</button>
        <button data-filter="network" data-table="highlight">Network</button>
        <button data-filter="exit" data-table="highlight">Exit</button>
      </div>
      <table id="highlight">
        <thead>
          <tr>
            <th>Offset</th>
            <th>Time</th>
            <th>PID</th>
            <th>Kind</th>
            <th>Syscall</th>
            <th>Summary</th>
            <th>Detail</th>
          </tr>
        </thead>
        <tbody>
          {highlight_rows}
        </tbody>
      </table>
      <details>
        <summary>Full observed log ({len(session.events)} events, including runtime opens)</summary>
        <table>
          <thead>
            <tr>
              <th>Offset</th>
              <th>Time</th>
              <th>PID</th>
              <th>Kind</th>
              <th>Syscall</th>
              <th>Summary</th>
              <th>Detail</th>
            </tr>
          </thead>
          <tbody>
            {all_rows}
          </tbody>
        </table>
      </details>
    </section>
    <footer>Every row comes from a strace log of this run. The recorder does not invent events. Runtime paths are grouped for reading; they remain in the session.</footer>
  </main>
  <script>
    const buttons = document.querySelectorAll("button[data-filter]");
    const rows = document.querySelectorAll("#highlight tr.event");
    buttons.forEach((button) => {{
      button.addEventListener("click", () => {{
        buttons.forEach((item) => item.classList.remove("active"));
        button.classList.add("active");
        const filter = button.getAttribute("data-filter");
        rows.forEach((row) => {{
          row.style.display = (filter === "all" || row.dataset.kind === filter) ? "" : "none";
        }});
      }});
    }});
  </script>
</body>
</html>
"""


def write_html(session: Session, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_html(session), encoding="utf-8")
