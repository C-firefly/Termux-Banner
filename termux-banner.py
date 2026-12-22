#!/usr/bin/env python3
# TERMUX-BANNER-ENGINE v3
"""
Termux-Banner runtime.

This is the small program your shell runs every time a session starts.
setup-banner.py installs it to ~/.my_bin/Banner/termux-banner.py and writes
your choices to ~/.my_bin/Banner/config.json -- this file never needs editing.

    python termux-banner.py --force      show the banner even when not in a terminal
    python termux-banner.py --debug      show errors (normally they are swallowed)
    python termux-banner.py --version
    python termux-banner.py --help

It must never break your shell: every error is swallowed unless you use --debug.
To change the banner run:  python ~/.my_bin/Banner/setup-banner.py
"""
import json
import os
import random
import re
import runpy
import shutil
import subprocess
import sys
import time
import warnings
from pathlib import Path

ENGINE_VERSION = 3
HERE = Path(__file__).resolve().parent
HOME = Path.home()
USER_FILE = HOME / ".my_bin" / "User" / "user_info.json"
DEBUG = False

try:
    from rich import box
    from rich.align import Align
    from rich.console import Console
    from rich.panel import Panel
    from rich.text import Text
    HAVE_RICH = True
except ImportError:  # banner still works (plain) without rich
    HAVE_RICH = False

# --------------------------------------------------------------------------
# settings
# --------------------------------------------------------------------------
DEFAULTS = {
    "version": 3,
    "mode": "python",          # python | animated | ascii | custom | text | random
    "python_banner": "dash_system.py",
    "animated_banner": "anim_system_scan.py",
    "ascii_banner": "",        # file name in ascii_banners/ (or "file.json#N")
    "text": "",                # text mode; empty = "banner_title" from user_info.json
    "font": "slant",
    "theme": "matrix",
    "recolor": False,          # recolour ASCII banners with the theme
    "frame": "rounded",        # none | rounded | heavy | double | square
    "animate": False,
    "clear_screen": True,
    "greeting": True,
    "clock": True,
    "storage": False,
    "tagline": "",
    "random_slow": False,      # let random mode also pick animated banners
}

THEMES = {
    "matrix":  ["#00ff41", "#008f11"],
    "fire":    ["#ff2d00", "#ff8c00", "#ffd400"],
    "ocean":   ["#00e5ff", "#0072ff", "#3a1c71"],
    "neon":    ["#ff00ff", "#8a2be2", "#00e5ff"],
    "sunset":  ["#ff5e62", "#ff9966", "#ffd194"],
    "rainbow": ["#ff0000", "#ff8000", "#ffff00", "#00ff00",
                "#00ffff", "#0080ff", "#ff00ff"],
    "ice":     ["#ffffff", "#7dd3fc", "#38bdf8"],
    "gold":    ["#fff3b0", "#ffd400", "#b8860b"],
    "blood":   ["#ff4d4d", "#b30000", "#4d0000"],
    "green":   ["#00ff41"],
    "cyan":    ["#00e5ff"],
    "red":     ["#ff2b2b"],
    "yellow":  ["#ffd400"],
    "magenta": ["#ff4dff"],
    "white":   ["#ffffff"],
    "lava":      ["#ff1744", "#ff6d00", "#ffab00"],
    "cyberpunk": ["#00fff0", "#7a00ff", "#ff00aa"],
    "toxic":     ["#b6ff00", "#00ff88"],
    "python":    ["#4b8bbe", "#ffd43b"],
    "mint":      ["#a8ffcf", "#2ee59d", "#0fa968"],
    "candy":     ["#ff9ecb", "#c77dff", "#6ec1ff"],
    "midnight":  ["#a5b4ff", "#5b6cff", "#2a2f7a"],
}

FRAMES = {"rounded": "ROUNDED", "heavy": "HEAVY",
          "double": "DOUBLE", "square": "SQUARE"}

CURATED_FONTS = [
    "slant", "standard", "small", "big", "banner3", "doom", "block", "bloody",
    "cybermedium", "cyberlarge", "digital", "graffiti", "isometric1",
    "larry3d", "ogre", "shadow", "speed", "starwars", "stop", "univers",
    "ansi_shadow", "calvin_s", "colossal", "epic", "mini", "rectangles",
]

# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def load_config(base=HERE):
    cfg = dict(DEFAULTS)
    data = load_json(Path(base) / "config.json", {})
    if isinstance(data, dict):
        cfg.update({k: v for k, v in data.items() if k in DEFAULTS})
    return cfg


def save_config(cfg, base=HERE):
    base = Path(base)
    base.mkdir(parents=True, exist_ok=True)
    tmp = base / "config.json.tmp"
    clean = {k: cfg[k] for k in DEFAULTS if k in cfg}
    tmp.write_text(json.dumps(clean, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    os.replace(tmp, base / "config.json")


def load_user():
    data = load_json(USER_FILE, {})
    if not isinstance(data, dict):
        data = {}
    name = str(data.get("name") or data.get("username") or "USER")
    title = str(data.get("banner_title") or "TERMUX")
    return name, title


def term_width(default=40):
    return shutil.get_terminal_size((default, 20)).columns


def natural_key(s):
    return [int(t) if t.isdigit() else t.lower()
            for t in re.split(r"(\d+)", s)]


_MARKUP_RE = re.compile(r"\[/?(?:[A-Za-z#][A-Za-z0-9_ #,.]*)?\]")


def strip_markup(s):
    return _MARKUP_RE.sub("", s)


# --------------------------------------------------------------------------
# colour
# --------------------------------------------------------------------------
def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def gradient_color(stops, t):
    """Colour at position t (0..1) along a list of hex stops."""
    t = min(max(t, 0.0), 1.0)
    if len(stops) == 1:
        return stops[0]
    pos = t * (len(stops) - 1)
    i = min(int(pos), len(stops) - 2)
    f = pos - i
    a, b = _rgb(stops[i]), _rgb(stops[i + 1])
    return "#%02x%02x%02x" % tuple(round(a[k] + (b[k] - a[k]) * f)
                                   for k in range(3))


def accent(stops):
    return gradient_color(stops, 0.5)


def gradient_text(lines, stops):
    """Rich Text with a diagonal gradient; lines padded so art stays aligned."""
    width = max((len(l) for l in lines), default=1) or 1
    n = len(lines)
    text = Text(no_wrap=True, overflow="crop")
    for i, line in enumerate(lines):
        line = line.ljust(width)
        for j, ch in enumerate(line):
            if ch == " ":
                text.append(ch)
            else:
                t = 0.65 * (i / max(n - 1, 1)) + 0.35 * (j / max(width - 1, 1))
                text.append(ch, style=gradient_color(stops, t))
        if i < n - 1:
            text.append("\n")
    return text


def markup_text(s):
    try:
        return Text.from_markup(s)
    except Exception:
        return Text(strip_markup(s))


# --------------------------------------------------------------------------
# figlet text banners
# --------------------------------------------------------------------------
def available_fonts():
    try:
        import pyfiglet
        have = set(pyfiglet.FigletFont.getFonts())
        return [f for f in CURATED_FONTS if f in have]
    except Exception:
        return []


def _figlet(text, font, width):
    out = None
    try:
        import pyfiglet
        out = pyfiglet.figlet_format(text, font=font, width=max(width, 20))
    except Exception:
        exe = shutil.which("figlet")
        if exe:
            try:
                out = subprocess.run(
                    [exe, "-f", font, "-w", str(width), text],
                    capture_output=True, text=True, timeout=3).stdout
            except Exception:
                out = None
    if not out:
        return None
    lines = [l.rstrip() for l in out.rstrip("\n").split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines or None


def figlet_lines(text, font, width):
    """Big letters that fit the screen; falls back to smaller fonts."""
    text = (text or "").strip() or "TERMUX"
    tried = []
    for f in (font, "small", "standard", "mini"):
        if f in tried:
            continue
        tried.append(f)
        lines = _figlet(text, f, 300)       # natural width first
        if lines and max(len(l) for l in lines) <= width:
            return lines
    lines = _figlet(text, "small", width)    # last resort: let figlet wrap
    return lines or [text.upper()]


# --------------------------------------------------------------------------
# banner sources
# --------------------------------------------------------------------------
SCRIPT_DIRS = {"python": "python_banners", "animated": "animated_banners"}
CATEGORIES = {"nature": "Nature", "color": "Colour", "dash": "Dash",
              "hacker": "Hacker", "anim": ""}


def sort_key(name):
    return natural_key(name)


def list_scripts(kind, base=HERE):
    d = Path(base) / SCRIPT_DIRS[kind]
    if not d.is_dir():
        return []
    return sorted((p.name for p in d.glob("*.py") if not p.name.startswith("_")),
                  key=sort_key)


def list_python_banners(base=HERE):            # kept for old callers
    return list_scripts("python", base)


def script_path(base, name):
    """Find a banner script in python_banners/ or animated_banners/."""
    for folder in SCRIPT_DIRS.values():
        p = Path(base) / folder / name
        if p.is_file():
            return p
    return None


def banner_label(fname):
    stem = fname[:-3] if fname.endswith(".py") else fname
    head, _, rest = stem.partition("_")
    if head in CATEGORIES and rest:
        nice = rest.replace("_", " ").title()
        return "%s: %s" % (CATEGORIES[head], nice) if CATEGORIES[head] else nice
    return stem.replace("_", " ").title()


def is_slow(path):
    try:
        return "sleep(" in Path(path).read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return False


def pretty_name(stem):
    stem = re.sub(r"^\d+[_-]?", "", stem)
    return stem.replace("_", " ").replace("-", " ").title() or "Banner"


def parse_banner_text(raw):
    """Split optional '#!key value' header lines from the art of a .txt banner."""
    meta = {}
    lines = raw.replace("\t", "    ").split("\n")
    while lines and lines[0].startswith("#!"):
        key, _, val = lines.pop(0)[2:].strip().partition(" ")
        meta[key.lower()] = val.strip()
    lines = [l.rstrip() for l in lines]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return meta, lines


def _item(id_, name, art, markup, theme=None, frame=None, dynamic=None):
    return {"id": id_, "name": name, "art": art, "markup": markup,
            "theme": theme, "frame": frame, "dynamic": dynamic}


def load_ascii(base=HERE):
    """All ASCII banners from ascii_banners/ (*.txt and *.json).

    .txt  : optional header lines  #!name  #!theme  #!frame none  #!markup
    .json : a list, or {"banners": [...]}; each entry is a string (Rich markup)
            or {"name", "art", "theme", "frame", "markup"}.
    """
    base = Path(base)
    items = []
    d = base / "ascii_banners"
    if d.is_dir():
        for p in sorted(d.iterdir(), key=lambda q: sort_key(q.name)):
            if not p.is_file() or p.name.startswith(("_", ".")):
                continue
            ext = p.suffix.lower()
            if ext == ".txt":
                try:
                    raw = p.read_text(encoding="utf-8-sig")
                except Exception:
                    continue
                meta, lines = parse_banner_text(raw)
                if any(l.strip() for l in lines) or "render" in meta:
                    items.append(_item(p.name, meta.get("name") or pretty_name(p.stem),
                                       "\n".join(lines), "markup" in meta,
                                       meta.get("theme"), meta.get("frame"),
                                       meta if "render" in meta else None))
            elif ext == ".json":
                data = load_json(p, None)
                entries = data.get("banners") if isinstance(data, dict) else data
                if not isinstance(entries, list):
                    continue
                for i, e in enumerate(entries):
                    if isinstance(e, str):
                        e = {"art": e, "markup": True}
                    if not isinstance(e, dict) or not str(e.get("art", "")).strip():
                        continue
                    items.append(_item(
                        "%s#%d" % (p.name, i),
                        str(e.get("name") or "%s %d" % (pretty_name(p.stem), i + 1)),
                        str(e["art"]).strip("\n"), bool(e.get("markup", False)),
                        e.get("theme"), e.get("frame")))
    return items


def find_ascii(items, banner_id=""):
    for it in items:
        if banner_id and it["id"] == banner_id:
            return it
    return items[0] if items else None


# --------------------------------------------------------------------------
# dynamic title logos: ascii_banners/*.txt with a "#!render" header are drawn
# at launch from your banner_title / name, so your word never sits in a file.
# --------------------------------------------------------------------------
_F5 = {
    "A": " ### |#   #|#####|#   #|#   #", "B": "#### |#   #|#### |#   #|#### ",
    "C": " ####|#    |#    |#    | ####", "D": "#### |#   #|#   #|#   #|#### ",
    "E": "#####|#    |#### |#    |#####", "F": "#####|#    |#### |#    |#    ",
    "G": " ####|#    |#  ##|#   #| ####", "H": "#   #|#   #|#####|#   #|#   #",
    "I": "#####|  #  |  #  |  #  |#####", "J": " ####|   # |   # |#  # | ##  ",
    "K": "#   #|#  # |###  |#  # |#   #", "L": "#    |#    |#    |#    |#####",
    "M": "#   #|## ##|# # #|#   #|#   #", "N": "#   #|##  #|# # #|#  ##|#   #",
    "O": " ### |#   #|#   #|#   #| ### ", "P": "#### |#   #|#### |#    |#    ",
    "Q": " ### |#   #|#   #|#  # | ## #", "R": "#### |#   #|#### |#  # |#   #",
    "S": " ####|#    | ### |    #|#### ", "T": "#####|  #  |  #  |  #  |  #  ",
    "U": "#   #|#   #|#   #|#   #| ### ", "V": "#   #|#   #|#   #| # # |  #  ",
    "W": "#   #|#   #|# # #|## ##|#   #", "X": "#   #| # # |  #  | # # |#   #",
    "Y": "#   #| # # |  #  |  #  |  #  ", "Z": "#####|   # |  #  | #   |#####",
    "0": " ### |#  ##|# # #|##  #| ### ", "1": "  #  | ##  |  #  |  #  | ### ",
    "2": " ### |#   #|  ## | #   |#####", "3": "#### |    #| ### |    #|#### ",
    "4": "#  # |#  # |#####|   # |   # ", "5": "#####|#    |#### |    #|#### ",
    "6": " ### |#    |#### |#   #| ### ", "7": "#####|   # |  #  | #   | #   ",
    "8": " ### |#   #| ### |#   #| ### ", "9": " ### |#   #| ####|    #| ### ",
    "-": "     |     |#####|     |     ", "_": "     |     |     |     |#####",
    ".": "     |     |     |  #  |  #  ", " ": "  |  |  |  |  ",
}
_F3 = {
    "A": " # |# #|###|# #|# #", "B": "## |# #|## |# #|## ", "C": " ##|#  |#  |#  | ##",
    "D": "## |# #|# #|# #|## ", "E": "###|#  |## |#  |###", "F": "###|#  |## |#  |#  ",
    "G": " ##|#  |# #|# #| ##", "H": "# #|# #|###|# #|# #", "I": "###| # | # | # |###",
    "J": "  #|  #|  #|# #| # ", "K": "# #|# #|## |# #|# #", "L": "#  |#  |#  |#  |###",
    "M": "# #|###|###|# #|# #", "N": "## |# #|# #|# #|# #", "O": " # |# #|# #|# #| # ",
    "P": "## |# #|## |#  |#  ", "Q": " # |# #|# #|## | ##", "R": "## |# #|## |# #|# #",
    "S": " ##|#  | # |  #|## ", "T": "###| # | # | # | # ", "U": "# #|# #|# #|# #|###",
    "V": "# #|# #|# #|# #| # ", "W": "# #|# #|###|###|# #", "X": "# #|# #| # |# #|# #",
    "Y": "# #|# #| # | # | # ", "Z": "###|  #| # |#  |###",
    "0": "###|# #|# #|# #|###", "1": " # |## | # | # |###", "2": "###|  #|###|#  |###",
    "3": "###|  #|###|  #|###", "4": "# #|# #|###|  #|  #", "5": "###|#  |###|  #|###",
    "6": "###|#  |###|# #|###", "7": "###|  #|  #|  #|  #", "8": "###|# #|###|# #|###",
    "9": "###|# #|###|  #|###", "-": "   |   |###|   |   ", "_": "   |   |   |   |###",
    ".": "   |   |   |   | # ", " ": " | | | | ",
}


def _bitmap(text, font, gap=1):
    rows = [[] for _ in range(5)]
    glyphs = [font[c].split("|") for c in text]
    for i, g in enumerate(glyphs):
        for r in range(5):
            rows[r].extend(ch == "#" for ch in g[r])
            if i < len(glyphs) - 1:
                rows[r].extend([False] * gap)
    return rows


def _st_solid(bm):
    return ["".join("█" if p else " " for p in row) for row in bm]


def _st_shadow(bm):
    h, w = len(bm), len(bm[0])
    out = []
    for y in range(h + 1):
        line = ""
        for x in range(w + 1):
            on = y < h and x < w and bm[y][x]
            sh = y > 0 and x > 0 and bm[y - 1][x - 1]
            line += "█" if on else ("░" if sh else " ")
        out.append(line)
    return out


def _st_half(bm):
    out = []
    for r in range(0, len(bm), 2):
        line = ""
        for x in range(len(bm[0])):
            t = bm[r][x]
            b = bm[r + 1][x] if r + 1 < len(bm) else False
            line += "█" if t and b else "▀" if t else "▄" if b else " "
        out.append(line)
    return out


def _st_fade(bm):
    shade = ["█", "█", "▓", "▒", "░"]
    return ["".join(shade[y] if p else " " for p in row) for y, row in enumerate(bm)]


def _st_led(bm):
    return ["".join("● " if p else "· " for p in row).rstrip() for row in bm]


def _st_slash(bm):
    return ["".join(("╱" if (x + y) % 2 else "╲") if p else " " for x, p in enumerate(row))
            for y, row in enumerate(bm)]


_STYLES = {"solid": _st_solid, "shadow": _st_shadow, "half": _st_half,
           "fade": _st_fade, "led": _st_led, "slash": _st_slash}


def _fit_word(text, style, fonts, limit):
    """Render text in the first font that fits; else shrink / stack / truncate."""
    for font in fonts:
        lines = _STYLES[style](_bitmap(text, font))
        if max(len(l) for l in lines) <= limit:
            return lines
    words = text.split()
    if len(words) > 1:
        out = []
        for w in words:
            out += _fit_word(w, style, fonts, limit) + [""]
        return out[:-1]
    n = max(1, (limit + 1) // (len(_STYLES[style](_bitmap("I", fonts[-1]))[0]) + 1))
    return _STYLES[style](_bitmap(text[:n], fonts[-1]))


def dyn_lines(meta, title, name, cols):
    """Lines for a '#!render' banner, built from your title / name at launch."""
    text = (meta.get("text") or "{title}").replace("{title}", title).replace("{name}", name)
    text = "".join(c if c in _F5 else (" " if c.isspace() else "-") for c in text.upper())
    text = " ".join(text.split()) or "TERMUX"
    kind = (meta.get("render") or "solid").lower()
    fonts = {"5": [_F5], "3": [_F3]}.get(str(meta.get("font", "auto")), [_F5, _F3])
    limit = max(cols - 4, 16)
    if kind in _STYLES:
        return _fit_word(text, kind, fonts, limit)
    art = _fit_word(text, "half", [_F3], 30)          # badges: compact title inside
    if kind == "window":
        host = (meta.get("host") or "termux").lower()
        inner = 34
        dots = " ● ● ●"
        out = ["╭" + "─" * inner + "╮", "│" + dots + (host + " ").rjust(inner - len(dots)) + "│",
               "├" + "─" * inner + "┤", "│" + " " * inner + "│"]
        out += ["│" + l.center(inner) + "│" for l in art]
        return out + ["│" + " " * inner + "│", "│ $ welcome_".ljust(inner + 1) + "│",
                      "╰" + "─" * inner + "╯"]
    if kind == "hud":
        w = 36
        sub = "▪ " + (meta.get("sub") or "SYSTEM ONLINE") + " ▪"
        return (["┏━━" + " " * (w - 6) + "━━┓", ""] + [l.center(w) for l in art] +
                ["", sub.center(w), "┗━━" + " " * (w - 6) + "━━┛"])
    if kind == "double":
        w = 34
        sub = meta.get("sub") or "t e r m i n a l   f i r s t"
        out = ["╔" + "═" * w + "╗", "║" + " " * w + "║"]
        out += ["║" + l.center(w) + "║" for l in art]
        return out + ["║" + " " * w + "║", "╠" + "═" * w + "╣", "║" + sub.center(w) + "║",
                      "╚" + "═" * w + "╝"]
    if kind == "ribbon":
        t = " ".join(text)[: max(cols - 12, 8)]
        w = len(t) + 8
        return ["  ╭" + "─" * w + "╮", "◀━┫" + t.center(w) + "┣━▶", "  ╰" + "─" * w + "╯"]
    return _fit_word(text, "solid", fonts, limit)


def load_custom(base=HERE):
    p = Path(base) / "custom_banner.txt"
    try:
        lines = p.read_text(encoding="utf-8").replace("\t", "    ").split("\n")
    except Exception:
        return []
    lines = [l.rstrip() for l in lines]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def run_python_banner(path, isolate=False, timeout=15):
    """Run one of the python_banners scripts. Returns True on success."""
    if isolate:
        try:
            r = subprocess.run([sys.executable, str(path)], timeout=timeout)
            return r.returncode == 0
        except subprocess.TimeoutExpired:
            print("[timed out]")
        except KeyboardInterrupt:
            pass
        return False
    try:
        with warnings.catch_warnings():     # never print SyntaxWarnings at shell start
            warnings.simplefilter("ignore")
            runpy.run_path(str(path), run_name="__main__")
        return True
    except KeyboardInterrupt:
        return True
    except BaseException:               # includes SystemExit from exit()
        if DEBUG:
            raise
        return False


def pick_random(cfg, base=HERE):
    pool = [("python", f) for f in list_scripts("python", base)]
    if cfg.get("random_slow"):
        pool += [("animated", f) for f in list_scripts("animated", base)]
    pool += [("ascii", it["id"]) for it in load_ascii(base)]
    return random.choice(pool) if pool else None


# --------------------------------------------------------------------------
# output
# --------------------------------------------------------------------------
def make_console():
    return Console(highlight=False) if HAVE_RICH else None


def clear_screen():
    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()


def emit(console, renderable, animate):
    if not animate:
        console.print(renderable)
        return
    with console.capture() as cap:
        console.print(renderable)
    lines = cap.get().rstrip("\n").split("\n")
    delay = min(0.05, 0.7 / max(len(lines), 1))
    for line in lines:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()
        time.sleep(delay)


def plain_show(lines):
    cols = term_width()
    w = max((len(l) for l in lines), default=0)
    pad = " " * max((cols - w) // 2, 0)
    for l in lines:
        print(pad + l)


def show_art(console, cfg, lines=None, markup=None, theme=None, frame=None):
    """Colour + frame + print a banner. Returns True if anything was shown."""
    if markup is not None:
        plain = strip_markup(markup).strip("\n").split("\n")
    else:
        plain = list(lines or [])
    plain = [l.rstrip() for l in plain]
    if not any(l.strip() for l in plain):
        return False
    if not HAVE_RICH:
        plain_show(plain)
        return True

    stops = THEMES.get(theme or cfg["theme"], THEMES["matrix"])
    frame = frame or cfg["frame"]
    if markup is not None and not cfg["recolor"]:
        art = markup_text(markup.strip("\n"))
        art.no_wrap = True
        art.overflow = "crop"
    else:
        art = gradient_text(plain, stops)

    width = max(len(l) for l in plain)
    if frame in FRAMES and width + 4 <= console.width:
        art = Panel(art, box=getattr(box, FRAMES[frame]),
                    border_style=accent(stops), expand=False, padding=(0, 1))
    emit(console, Align.center(art), cfg["animate"])
    return True


def show_item(console, cfg, it):
    """Show one ASCII banner item (see load_ascii)."""
    theme = cfg["theme"] if (cfg["recolor"] or it["theme"] not in THEMES) else it["theme"]
    frame = "none" if it["frame"] == "none" else cfg["frame"]
    if it.get("dynamic"):
        name, title = load_user()
        lines = dyn_lines(it["dynamic"], title, name, term_width())
        return show_art(console, cfg, lines=lines, theme=theme, frame=frame)
    if it["markup"]:
        return show_art(console, cfg, markup=it["art"], theme=theme, frame=frame)
    return show_art(console, cfg, lines=it["art"].split("\n"), theme=theme, frame=frame)


def greeting():
    h = time.localtime().tm_hour
    if h < 5:
        return "Good night"
    if h < 12:
        return "Good morning"
    if h < 17:
        return "Good afternoon"
    if h < 22:
        return "Good evening"
    return "Good night"


def info_parts(cfg, name):
    parts = []
    if cfg["greeting"]:
        parts.append("%s, %s" % (greeting(), name))
    if cfg["clock"]:
        parts.append(time.strftime("%a %d %b  %H:%M"))
    if cfg["storage"]:
        try:
            free = shutil.disk_usage(str(HOME)).free / 1e9
            parts.append("%.1f GB free" % free)
        except Exception:
            pass
    if cfg["tagline"]:
        parts.append(str(cfg["tagline"]))
    return parts


def wrap_parts(parts, width, sep="  •  "):
    lines, cur = [], ""
    for p in parts:
        nxt = p if not cur else cur + sep + p
        if cur and len(nxt) > width:
            lines.append(cur)
            cur = p
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    return lines


def show_info(console, cfg, name):
    parts = info_parts(cfg, name)
    if not parts:
        return
    lines = wrap_parts(parts, max(term_width() - 2, 20))
    if HAVE_RICH:
        console.print()
        for l in lines:
            console.print(Align.center(Text(l, style="dim")))
    else:
        print()
        plain_show(lines)


# --------------------------------------------------------------------------
# main entry
# --------------------------------------------------------------------------
def render(cfg, base=HERE, preview=False, isolate=False):
    """Print the banner described by cfg. preview=True never clears the screen."""
    base = Path(base)
    console = make_console()
    name, title = load_user()
    mode, sel = cfg["mode"], None

    if mode == "random":
        pick = pick_random(cfg, base)
        mode, sel = pick if pick else ("text", None)

    if cfg["clear_screen"] and not preview:
        clear_screen()

    ok = False
    if mode in ("python", "animated"):
        name = sel or cfg["animated_banner" if mode == "animated" else "python_banner"]
        path = script_path(base, name)
        if path is None:                       # chosen file is gone: use the first one
            files = list_scripts(mode, base)
            path = script_path(base, files[0]) if files else None
        if path:
            ok = run_python_banner(path, isolate=isolate)
    elif mode == "ascii":
        items = load_ascii(base)
        bid = sel or cfg["ascii_banner"]
        it = find_ascii(items, bid)
        if it:
            ok = show_item(console, cfg, it)
    elif mode == "custom":
        ok = show_art(console, cfg, lines=load_custom(base))
    elif mode == "text":
        text = cfg["text"] or title
        lines = figlet_lines(text, cfg["font"], max(term_width() - 6, 20))
        ok = show_art(console, cfg, lines=lines)

    if not ok:                           # something is missing: never show nothing
        lines = figlet_lines(title, "small", max(term_width() - 6, 20))
        show_art(console, cfg, lines=lines)

    show_info(console, cfg, name)


def main(argv=None):
    global DEBUG
    argv = sys.argv[1:] if argv is None else argv
    if "--help" in argv or "-h" in argv:
        print(__doc__.strip())
        return 0
    if "--version" in argv:
        print("termux-banner engine v%d" % ENGINE_VERSION)
        return 0
    DEBUG = "--debug" in argv
    if "--force" not in argv and not sys.stdout.isatty():
        return 0
    try:
        render(load_config())
    except KeyboardInterrupt:
        pass
    except Exception:
        if DEBUG:
            raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
