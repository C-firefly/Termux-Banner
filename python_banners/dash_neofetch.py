# Termux-Banner extra banner. Drop into python_banners/ (managed by setup-banner.py).
# Needs only `rich`. Reads your name/title from ~/.my_bin/User/user_info.json.
import calendar
import colorsys
import json
import math
import os
import platform
import random
import shutil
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


name, title, device = user()
LOGO = [
    r"  ╭──────────╮ ",
    r"  │ ❯_       │ ",
    r"  │          │ ",
    r"  │  TERMUX  │ ",
    r"  ╰──────────╯ ",
    r"     ▀▀▀▀▀▀    ",
]
info = []
info.append((name.lower() + "@" + device.lower().replace(" ", "-"), None))
info.append(("─" * 16, "dim"))
info.append(("os      " + platform.system() + " " + platform.release().split("-")[0], None))
info.append(("arch    " + (platform.machine() or "?"), None))
info.append(("shell   " + os.path.basename(os.environ.get("SHELL", "sh")), None))
info.append(("python  " + platform.python_version(), None))
up = uptime()
if up:
    info.append(("uptime  " + up, None))
d = disk()
if d:
    info.append(("disk    %s / %s" % (gb(d[0]), gb(d[1])), None))
m = meminfo()
if m:
    info.append(("memory  %s / %s" % (gb(m[0]), gb(m[1])), None))
side = COLS >= 46
n = max(len(LOGO) if side else 0, len(info))
lw = len(LOGO[0])
t = Text(no_wrap=True, overflow="crop")
for i in range(n):
    if side:
        if i < len(LOGO):
            t.append(LOGO[i], style="#00e5ff" if i != 3 else "bold #00ff41")
        else:
            t.append(" " * lw)
    if i < len(info):
        txt, st = info[i]
        if st is None and " " in txt and i > 1:
            k, v = txt.split(" ", 1)
            t.append(k, style="bold #00e5ff")
            t.append(v, style="white")
        else:
            t.append(txt, style="bold #00ff41" if i == 0 else (st or ""))
    if i < n - 1:
        t.append("\n")
show(t)
pal = Text()
for c in range(8):
    pal.append("███", style="color(%d)" % c)
console.print()
show(pal)
