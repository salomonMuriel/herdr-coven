# Prints a terminal's first paint from hc attach, styles included (hc read gives text only).
# Watches only (--observe), at the terminal's own size so rows match its screen; sends only the detach key.
import fcntl
import json
import os
import select
import struct
import subprocess
import sys
import termios
import time
from pathlib import Path

HC = str(Path.home() / ".local/bin/hc")
DETACH = b"\x1c"
# hc attach asks the viewer for its colors first and paints once that goes unanswered.
PAINT_START = b"\x1b[2J"
QUIET_S = 0.3
LIMIT_S = 4.0


def size_of(terminal: str) -> tuple[int, int]:
    result = subprocess.run([HC, "get", terminal, "--json"], capture_output=True, text=True, timeout=3)
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or f"hc get {terminal} failed")
    facts = json.loads(result.stdout)
    return facts["cols"], facts["rows"]


def read_paint(master: int) -> bytes:
    paint = b""
    deadline = time.monotonic() + LIMIT_S
    while time.monotonic() < deadline:
        ready, _, _ = select.select([master], [], [], QUIET_S)
        if not ready:
            if PAINT_START in paint:
                return paint
            continue
        try:
            chunk = os.read(master, 65536)
        except OSError:
            return paint
        if not chunk:
            return paint
        paint += chunk
    return paint


def first_paint(terminal: str) -> bytes:
    cols, rows = size_of(terminal)
    master, slave = os.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
    attach = subprocess.Popen([HC, "attach", "--observe", terminal], stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
    os.close(slave)
    try:
        return read_paint(master)
    finally:
        os.write(master, DETACH)
        try:
            attach.wait(timeout=1)
        except subprocess.TimeoutExpired:
            attach.kill()
        os.close(master)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: first_paint.py <terminal>")
    paint = first_paint(sys.argv[1])
    if PAINT_START not in paint:
        raise SystemExit("no paint")
    sys.stdout.buffer.write(paint)


if __name__ == "__main__":
    main()
