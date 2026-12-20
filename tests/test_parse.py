from __future__ import annotations

from flightrec.parse import parse_trace


SAMPLE = """
5918  1797626730.927182 execve("/usr/bin/python3", ["python3", "-c", "print(1)"], 0x7ffe /* 44 vars */) = 0
5918  1797626730.942999 openat(AT_FDCWD</tmp>, "/tmp/marker.txt", O_RDONLY|O_CLOEXEC) = 3</tmp/marker.txt>
5919  1797626730.960592 execve("/bin/echo", ["/bin/echo", "x"], 0x7ffc /* 44 vars */ <unfinished ...>
5919  1797626730.960702 <... execve resumed>) = 0
5986  1797626735.983782 connect(3<TCP:[25139]>, {sa_family=AF_INET, sin_port=htons(34047), sin_addr=inet_addr("127.0.0.1")}, 16) = 0
5986  1797626735.984173 sendto(3<TCP:[127.0.0.1:45694->127.0.0.1:34047]>, "hi", 2, 0, NULL, 0) = 2
5986  1797626735.987589 +++ exited with 0 +++
""".strip()


def test_parse_process_file_and_network() -> None:
    events = parse_trace(SAMPLE)
    kinds = {event.kind for event in events}
    assert "process" in kinds
    assert "file" in kinds
    assert "network" in kinds
    assert "exit" in kinds

    files = [event for event in events if event.kind == "file"]
    assert any(event.path == "/tmp/marker.txt" for event in files)

    started = [event for event in events if event.syscall == "execve"]
    assert any(event.path == "/bin/echo" for event in started)

    connects = [event for event in events if event.syscall == "connect"]
    assert connects[0].address == "127.0.0.1:34047"


def test_unfinished_execve_is_stitched() -> None:
    events = parse_trace(SAMPLE)
    echo = [event for event in events if event.path == "/bin/echo"]
    assert echo
    assert echo[0].result == "0"
