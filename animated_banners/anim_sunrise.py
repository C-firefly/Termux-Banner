# Termux-Banner animated banner (uses sleep, ~1-1.5s). Drop into python_banners/ (managed by setup-banner.py).
# Needs only `rich`. Reads your name/title from ~/.my_bin/User/user_info.json.
import calendar
import colorsys
import json
import math
import os
import platform
import random
import shutil
import socket
import sys
import time
from pathlib import Path

from rich.align import Align
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

console = Console(highlight=False)
COLS = max(console.width, 24)
W = min(COLS - 2, 40)


def user():
    """(name, title, device) from ~/.my_bin/User/user_info.json."""
    try:
        with open(Path.home() / ".my_bin" / "User" / "user_info.json",
                  encoding="utf-8") as f:
            d = json.load(f)
        return (str(d.get("name") or d.get("username") or "USER"),
                str(d.get("banner_title") or "TERMUX"),
                str(d.get("device_name") or platform.node() or "termux"))
    except Exception:
        return "USER", "TERMUX", platform.node() or "termux"


def hexcolor(r, g, b):
    return "#%02x%02x%02x" % (int(max(0, min(255, r))), int(max(0, min(255, g))),
                              int(max(0, min(255, b))))


def hsv(h, s=1.0, v=1.0):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return hexcolor(r * 255, g * 255, b * 255)


def mix(c1, c2, t):
    t = max(0.0, min(1.0, t))
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return hexcolor(*[a[i] + (b[i] - a[i]) * t for i in range(3)])


def new_grid(w, h):
    return [[None] * w for _ in range(h)]


def put(grid, x, y, ch, style=""):
    if 0 <= y < len(grid) and 0 <= x < len(grid[0]):
        grid[y][x] = (ch, style)


def blit(grid, lines, cmap, ox, oy, default="white"):
    """Draw ASCII art onto a grid. cmap: char -> style or (style, glyph)."""
    for dy, line in enumerate(lines):
        for dx, ch in enumerate(line):
            if ch == " ":
                continue
            m = cmap.get(ch, default)
            style, glyph = m if isinstance(m, tuple) else (m, ch)
            put(grid, ox + dx, oy + dy, glyph, style)


def grid_text(grid):
    t = Text(no_wrap=True, overflow="crop")
    for y, row in enumerate(grid):
        for cell in row:
            if cell is None:
                t.append(" ")
            else:
                t.append(cell[0], style=cell[1])
        if y < len(grid) - 1:
            t.append("\n")
    return t


def show(renderable):
    console.print(Align.center(renderable))


def say(text, style=""):
    show(Text(text, style=style))


def big_text(text, width, fonts=("slant", "small", "standard", "mini")):
    """Figlet lines that fit `width`, or None if pyfiglet is unavailable."""
    try:
        import pyfiglet
    except Exception:
        return None
    for f in fonts:
        try:
            out = pyfiglet.figlet_format(text, font=f, width=300)
        except Exception:
            continue
        lines = [l.rstrip() for l in out.split("\n")]
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
        if lines and max(len(l) for l in lines) <= width:
            return lines
    return None


# ---- system info helpers (used by the dash_* banners) ---------------------
def uptime():
    try:
        with open("/proc/uptime") as f:
            s = int(float(f.read().split()[0]))
    except Exception:
        return None
    d, r = divmod(s, 86400)
    h, r = divmod(r, 3600)
    return ("%dd " % d if d else "") + "%dh %dm" % (h, r // 60)


def meminfo():
    try:
        info = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                info[k] = int(v.split()[0]) * 1024
        total = info["MemTotal"]
        avail = info.get("MemAvailable", info.get("MemFree", 0))
        return total - avail, total
    except Exception:
        return None


def battery():
    base = "/sys/class/power_supply/battery/"
    try:
        with open(base + "capacity") as f:
            cap = int(f.read())
        with open(base + "status") as f:
            st = f.read().strip()
        return cap, st
    except Exception:
        return None


def disk():
    try:
        u = shutil.disk_usage(str(Path.home()))
        return u.used, u.total
    except Exception:
        return None


def gb(n):
    return "%.1fG" % (n / 1e9)


def bar(pct, width=12):
    pct = max(0, min(100, pct))
    n = int(round(width * pct / 100.0))
    col = "#2ecc71" if pct < 60 else "#f1c40f" if pct < 85 else "#e74c3c"
    t = Text()
    t.append("█" * n, style=col)
    t.append("░" * (width - n), style="#3a3a3a")
    return t



# ---- animation + more system helpers --------------------------------------
def play(frames, delay=0.06):
    """Redraw frames in place and leave the last one on screen.
    Without a terminal (pipes, logs) only the final frame is printed."""
    live = console.is_terminal
    prev, last = 0, None
    try:
        if live:
            sys.stdout.write("\033[?25l")
        for fr in frames:
            if not live:
                last = fr
                continue
            with console.capture() as cap:
                console.print(fr)
            out = cap.get()
            if prev:
                sys.stdout.write("\033[%dA\r\033[J" % prev)
            sys.stdout.write(out)
            sys.stdout.flush()
            prev = out.count("\n")
            time.sleep(delay)
        if not live and last is not None:
            console.print(last)
    finally:
        if live:
            sys.stdout.write("\033[?25h")
            sys.stdout.flush()


def centered(grid):
    return Align.center(grid_text(grid))


def loadavg():
    try:
        return os.getloadavg()
    except Exception:
        return None


def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.2)
        s.connect(("10.255.255.255", 1))        # no packet is sent
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return None


def net_totals():
    try:
        rx = tx = 0
        with open("/proc/net/dev") as f:
            for line in f.readlines()[2:]:
                name, data = line.split(":", 1)
                if name.strip() == "lo":
                    continue
                cols = data.split()
                rx += int(cols[0])
                tx += int(cols[8])
        return rx, tx
    except Exception:
        return None


def human(n):
    for unit in ("B", "K", "M", "G", "T"):
        if n < 1024 or unit == "T":
            return ("%.0f%s" if unit == "B" else "%.1f%s") % (n, unit)
        n /= 1024.0


SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


name, title, _ = user()
w, h, hor = W, 12, 8
N = 22


def sky(t, p):
    night = (mix("#05081a", "#1b1b4b", t), mix("#05081a", "#1b1b4b", t))
    top = mix("#0b1026", "#4a6fd1", p)
    mid = mix("#1b2a49", "#e0679b", p)
    bot = mix("#1b2a49", "#ffb36b", p)
    return mix(top, mid, t * 2) if t < 0.5 else mix(mid, bot, (t - 0.5) * 2)


def frames():
    for f in range(N):
        p = f / float(N - 1)
        cx = w // 2
        cy = hor + 3 - int(round(p * 6.2))
        g = new_grid(w, h)
        for y in range(h):
            for x in range(w):
                if y < hor:
                    bg = sky(y / float(hor - 1), p)
                    d = ((x - cx) / 2.0) ** 2 + (y - cy) ** 2
                    if d <= 3.3 ** 2:
                        bg = mix("#fff3a0", "#ff9a3c", (1 - p) * 0.8 + (y - cy + 3) / 12.0)
                    fg, ch = "white", " "
                    if p < 0.5 and random.random() < 0.02 and bg < "#3":
                        ch, fg = "·", "#8a8fb5"
                    g[y][x] = (ch, "%s on %s" % (fg, bg))
                else:
                    k = (y - hor) / float(h - hor)
                    bg = mix("#0b1530", "#1b3a66", p * 0.6 + 0.1)
                    bg = mix(bg, "#07102a", k)
                    ch, fg = " ", "white"
                    if abs(x - cx) <= 5 - 2 * (y - hor) // 2 and (x + y) % 2 == 0 and p > 0.15:
                        ch, fg = "─", mix("#7a5a3a", "#ffd27d", p)
                    g[y][x] = (ch, "%s on %s" % (fg, bg))
        if p > 0.7:
            for _ in range(3):
                x, y = random.randrange(2, w - 2), random.randrange(1, 4)
                put(g, x, y, random.choice("vˇ"), "#2a1a33 on " + sky(y / float(hor - 1), p))
        yield centered(g)


play(frames(), 0.06)
hr = time.localtime().tm_hour
say("Good %s, %s" % ("morning" if hr < 12 else "afternoon" if hr < 18 else "evening", name), "bold #ffb36b")
