#!/usr/bin/env python3
"""
Termux Banner Manager v3

    python setup-banner.py              interactive menu
    python setup-banner.py --help       all options
    python setup-banner.py --usage      cheat sheet (what to type, what the keys do)
    python setup-banner.py --info       what this tool is + what is installed

Nothing here moves or deletes the files you run it from: banners are copied to
~/.my_bin/Banner and the shell startup block is added/removed between clear
markers (a one-time .tb-backup is kept of every file it edits).
"""
import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
SRC = Path(__file__).resolve().parent
BANNER_DIR = HOME / ".my_bin" / "Banner"
VERSION = "3.0"
sys.dont_write_bytecode = True

BEGIN = "# >>> termux-banner >>>"
END = "# <<< termux-banner <<<"

POSIX_BLOCK = (
    BEGIN + "\n"
    'if [ -t 1 ] && [ -f "$HOME/.my_bin/Banner/termux-banner.py" ]; then\n'
    '    python "$HOME/.my_bin/Banner/termux-banner.py"\n'
    "fi\n" + END + "\n"
)
FOLDERS = ("python_banners", "animated_banners", "ascii_banners")

FISH_BLOCK = (
    BEGIN + "\n"
    "if status is-interactive; and test -f $HOME/.my_bin/Banner/termux-banner.py\n"
    "    python $HOME/.my_bin/Banner/termux-banner.py\n"
    "end\n" + END + "\n"
)

# shell -> (rc file, where to put the block, block text)
# zsh gets the block at the TOP so it runs before a Powerlevel10k instant prompt.
SHELLS = {
    "bash": (HOME / ".bashrc", "append", POSIX_BLOCK),
    "zsh": (HOME / ".zshrc", "prepend", POSIX_BLOCK),
    "fish": (HOME / ".config" / "fish" / "config.fish", "append", FISH_BLOCK),
}
ALL_RC = [HOME / ".bashrc", HOME / ".bash_profile", HOME / ".profile",
          HOME / ".zshrc", HOME / ".zprofile",
          HOME / ".config" / "fish" / "config.fish"]

NEW_RE = re.compile(r"\n?" + re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?",
                    re.S)
# older versions used this block; it is removed on install so the banner never shows twice.
LEGACY_RE = re.compile(
    r"\n?# TERMUX BANNER[ \t]*\n"
    r"if \[ -f ~/\.my_bin/Banner/termux-banner\.py \]; then[ \t]*\n"
    r"(?:[ \t]*python ~/\.my_bin/Banner/termux-banner\.py[ \t]*\n)?"
    r"[ \t]*fi[ \t]*\n?")


class Quit(Exception):
    pass


# --------------------------------------------------------------------------
# dependencies / UI plumbing
# --------------------------------------------------------------------------
def ensure_deps():
    missing = [m for m in ("rich", "pyfiglet")
               if importlib.util.find_spec(m) is None]
    if not missing:
        return
    print("Installing Python packages: " + ", ".join(missing) + " ...")
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", *missing])
    importlib.invalidate_caches()
    if importlib.util.find_spec("rich") is None:
        print("Could not install 'rich'. Try:  pip install rich")
        sys.exit(1)


_console = None


def con():
    global _console
    if _console is None:
        from rich.console import Console
        _console = Console(highlight=False)
    return _console


def say(*a, **k):
    con().print(*a, **k)


def esc(s):
    from rich.markup import escape
    return escape(str(s))


def ask(prompt="> ", raw=False):
    try:
        s = input(prompt)
    except EOFError:
        raise Quit
    return s.rstrip("\r\n") if raw else s.strip()


def pause():
    say("\n[dim]Press Enter to continue...[/dim]", end="")
    ask("")


def cls():
    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()


def header(title):
    from rich.align import Align
    from rich.panel import Panel
    say(Align.center(Panel.fit("[bold green]%s[/bold green]" % title)))


def load_engine():
    path = BANNER_DIR / "termux-banner.py"
    spec = importlib.util.spec_from_file_location("tb_engine", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------
# installing assets and the shell hook
# --------------------------------------------------------------------------
def retire_old():
    """Remove files shipped by older versions so only the current banners remain."""
    for rel in ("banners.json", "banners.json.old", "termux-banner.legacy.py",
                "ascii_banners/classic.json"):
        f = BANNER_DIR / rel
        if f.is_file():
            f.unlink()
    for folder in ("python_banners", "animated_banners"):
        d = BANNER_DIR / folder
        if d.is_dir():
            for pat in ("default_banner_*.py", "full_default_banner_*.py"):
                for f in d.glob(pat):
                    f.unlink()
    adir, pdir = BANNER_DIR / "animated_banners", BANNER_DIR / "python_banners"
    if adir.is_dir() and pdir.is_dir():
        for f in adir.glob("*.py"):                     # animated ones live in their own folder
            twin = pdir / f.name
            if twin.is_file():
                twin.unlink()


def install_assets():
    """Copy engine + banner folders into ~/.my_bin/Banner (never moves your files)."""
    BANNER_DIR.mkdir(parents=True, exist_ok=True)
    if SRC.resolve() != BANNER_DIR.resolve():
        if not (SRC / "termux-banner.py").is_file():
            print("termux-banner.py not found next to setup-banner.py (%s)" % SRC)
            sys.exit(1)
        for name in ("termux-banner.py", "setup-banner.py"):
            if (SRC / name).is_file():
                shutil.copy2(SRC / name, BANNER_DIR / name)
        for folder in FOLDERS:
            if (SRC / folder).is_dir():
                shutil.copytree(SRC / folder, BANNER_DIR / folder, dirs_exist_ok=True)
    retire_old()


def strip_blocks(text):
    new = NEW_RE.sub("", text)
    new = LEGACY_RE.sub("", new)
    if text.startswith(BEGIN) or text.startswith("# TERMUX BANNER"):
        new = new.lstrip("\n")
    return new


def backup_once(path):
    bak = path.with_name(path.name + ".tb-backup")
    if path.exists() and not bak.exists():
        shutil.copy2(path, bak)


def detect_shells(forced=None):
    if forced:
        return [s for s in forced if s in SHELLS]
    sh = os.path.basename(os.environ.get("SHELL", ""))
    return [sh] if sh in SHELLS else ["bash"]


def remove_hooks():
    """Strip our block (v2 or v1) from every rc file. Returns files changed."""
    changed = []
    for rc in ALL_RC:
        if not rc.is_file():
            continue
        text = rc.read_text(errors="ignore")
        new = strip_blocks(text)
        if new != text:
            backup_once(rc)
            rc.write_text(new)
            changed.append(rc)
    return changed


def add_hooks(shells):
    remove_hooks()                      # idempotent; also migrates v1 installs
    done = []
    for sh in shells:
        rc, where, block = SHELLS[sh]
        rc.parent.mkdir(parents=True, exist_ok=True)
        text = rc.read_text(errors="ignore") if rc.exists() else ""
        backup_once(rc)
        if where == "prepend":
            new = block + ("\n" + text if text.strip() else "")
        else:
            new = (text.rstrip("\n") + "\n\n" if text.strip() else "") + block
        rc.write_text(new)
        done.append(rc)
    return done


def hooked_files():
    out = []
    for rc in ALL_RC:
        if rc.is_file():
            t = rc.read_text(errors="ignore")
            if BEGIN in t or LEGACY_RE.search(t):
                out.append(rc)
    return out


# --------------------------------------------------------------------------
# describing / applying settings
# --------------------------------------------------------------------------
def describe(engine, cfg, base=None):
    base = base or BANNER_DIR
    m = cfg["mode"]
    if m == "python":
        return "Python banner: " + engine.banner_label(cfg["python_banner"])
    if m == "animated":
        return "Animated banner: " + engine.banner_label(cfg["animated_banner"])
    if m == "ascii":
        items = engine.load_ascii(base)
        bid = cfg["ascii_banner"]
        it = engine.find_ascii(items, bid)
        return "ASCII banner: " + (it["name"] if it else "none")
    if m == "text":
        return "Text banner (%s, %s)" % (cfg["font"], cfg["theme"])
    if m == "custom":
        return "Custom pasted banner (%s)" % cfg["theme"]
    return "Random banner each launch"


def apply(engine, cfg, shells=None, show=True):
    engine.save_config(cfg, BANNER_DIR)
    files = add_hooks(detect_shells(shells))
    if show:
        cls()
        engine.render(cfg, base=BANNER_DIR, preview=True, isolate=True)
        say("\n[bold green]Installed![/bold green] Active in: " +
            ", ".join(esc(f.name) for f in files))
        say("[dim]Open a new Termux session (or run: exec $SHELL) to see it.[/dim]")


def preview_cfg(cfg, **over):
    c = dict(cfg)
    c.update(over)
    return c


# --------------------------------------------------------------------------
# generic browser: Enter = next, p = previous, number = jump, s = select
# --------------------------------------------------------------------------
def browse(title, labels, show, start=0):
    n = len(labels)
    if n == 0:
        say("[red]Nothing to show.[/red]")
        pause()
        return None
    i = start % n
    while True:
        cls()
        say("[bold cyan]%s[/bold cyan]  [dim]%d/%d[/dim]  [yellow]%s[/yellow]\n"
            % (esc(title), i + 1, n, esc(labels[i])))
        show(i)
        say("\n[dim]Enter=next  p=prev  number=jump  [/dim][bold green]s[/bold green]"
            "[dim]=select  q=back[/dim]")
        c = ask("> ").lower()
        if c in ("", "n"):
            i = (i + 1) % n
        elif c in ("p", "b"):
            i = (i - 1) % n
        elif c.isdigit() and 1 <= int(c) <= n:
            i = int(c) - 1
        elif c in ("s", "y", "ok"):
            return i
        elif c in ("q", "0", "x"):
            return None


# --------------------------------------------------------------------------
# menu actions
# --------------------------------------------------------------------------
def pick_scripts(engine, cfg, kind):
    files = engine.list_scripts(kind, BANNER_DIR)
    labels = [engine.banner_label(f) for f in files]
    key = "animated_banner" if kind == "animated" else "python_banner"
    start = files.index(cfg[key]) if cfg[key] in files else 0

    def show(i):
        engine.render(preview_cfg(cfg, mode=kind, **{key: files[i]}),
                      base=BANNER_DIR, preview=True, isolate=True)

    title = "Animated banners" if kind == "animated" else "Python banners"
    i = browse(title, labels, show, start)
    if i is not None:
        apply(engine, preview_cfg(cfg, mode=kind, **{key: files[i]}))
        pause()


def pick_python(engine, cfg):
    pick_scripts(engine, cfg, "python")


def pick_animated(engine, cfg):
    pick_scripts(engine, cfg, "animated")


def pick_ascii(engine, cfg):
    items = engine.load_ascii(BANNER_DIR)
    labels = [it["name"] for it in items]
    bid = cfg["ascii_banner"]
    cur = engine.find_ascii(items, bid)
    start = items.index(cur) if cur in items else 0

    def show(i):
        engine.render(preview_cfg(cfg, mode="ascii", ascii_banner=items[i]["id"]),
                      base=BANNER_DIR, preview=True)

    i = browse("ASCII banners", labels, show, start)
    if i is not None:
        apply(engine, preview_cfg(cfg, mode="ascii", ascii_banner=items[i]["id"]))
        pause()


def pick_theme(engine, cfg, sample_mode=None):
    names = list(engine.THEMES)
    mode = cfg["mode"]
    art_mode = mode in ("text", "custom", "ascii")
    start = names.index(cfg["theme"]) if cfg["theme"] in names else 0

    def show(i):
        c = preview_cfg(cfg, theme=names[i], recolor=True)
        if sample_mode or not art_mode:
            c["mode"] = sample_mode or "text"
        engine.render(c, base=BANNER_DIR, preview=True)

    i = browse("Colour themes", names, show, start)
    return None if i is None else names[i]


def make_text_banner(engine, cfg):
    fonts = engine.available_fonts()
    if not fonts and not shutil.which("figlet"):
        say("[red]Text banners need pyfiglet.[/red]  Run: [bold]pip install pyfiglet[/bold]")
        pause()
        return
    cls()
    _, title = engine.load_user()
    default = cfg["text"] or title
    say("Text to show as a big banner [dim](Enter = %s)[/dim]" % esc(default))
    text = ask("> ") or default
    font = cfg["font"]
    if fonts:
        start = fonts.index(font) if font in fonts else 0

        def show(i):
            engine.render(preview_cfg(cfg, mode="text", text=text, font=fonts[i]),
                          base=BANNER_DIR, preview=True)

        i = browse("Fonts", fonts, show, start)
        if i is None:
            return
        font = fonts[i]
    base = preview_cfg(cfg, mode="text", text=text, font=font)
    theme = pick_theme(engine, base, sample_mode="text")
    if theme is None:
        theme = cfg["theme"]
    apply(engine, preview_cfg(base, theme=theme))
    pause()


def read_pasted():
    say("[bold cyan]Paste your ASCII art.[/bold cyan] Finish with a line containing "
        "only [bold].[/bold]  (or two empty lines)")
    lines, blanks = [], 0
    while True:
        line = ask("", raw=True)      # keep leading spaces: they are the art
        if line.strip() == ".":
            break
        blanks = blanks + 1 if line == "" else 0
        if blanks >= 2:
            break
        lines.append(line)
    return lines


def custom_banner(engine, cfg):
    cls()
    header("CUSTOM BANNER")
    say("File path to load [dim](Enter = paste instead)[/dim]")
    p = ask("> ")
    if p:
        path = Path(os.path.expanduser(p))
        try:
            lines = path.read_text(encoding="utf-8-sig").split("\n")
        except Exception as e:
            say("[red]Could not read file:[/red] %s" % esc(e))
            pause()
            return
    else:
        lines = read_pasted()
    lines = [l.rstrip().replace("\t", "    ") for l in lines]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        say("[yellow]Nothing entered.[/yellow]")
        pause()
        return
    if len(lines) > 60:
        lines = lines[:60]
        say("[yellow]Only the first 60 lines are used.[/yellow]")
    width = max(len(l) for l in lines)
    if width > engine.term_width():
        say("[yellow]Warning: art is %d columns wide, your screen is %d - it will be "
            "cropped.[/yellow]" % (width, engine.term_width()))
    BANNER_DIR.mkdir(parents=True, exist_ok=True)
    (BANNER_DIR / "custom_banner.txt").write_text("\n".join(lines) + "\n",
                                                  encoding="utf-8")
    new = preview_cfg(cfg, mode="custom")
    cls()
    engine.render(new, base=BANNER_DIR, preview=True)
    say("\nInstall this banner? [bold green]Y[/bold green]/n  "
        "[dim](t = choose a colour theme first)[/dim]")
    c = ask("> ").lower()
    if c in ("n", "no"):
        return
    if c == "t":
        theme = pick_theme(engine, new, sample_mode="custom")
        if theme:
            new["theme"] = theme
    apply(engine, new)
    pause()


def random_mode(engine, cfg):
    apply(engine, preview_cfg(cfg, mode="random"), show=False)
    n_py = len(engine.list_scripts("python", BANNER_DIR))
    n_an = len(engine.list_scripts("animated", BANNER_DIR)) if cfg["random_slow"] else 0
    n_as = len(engine.load_ascii(BANNER_DIR))
    say("\n[bold green]Random mode on[/bold green] - a different banner on every launch "
        "[dim](%d python + %d ascii + %d animated)[/dim]" % (n_py, n_as, n_an))
    say("[dim]Animated banners join the pool only if you enable "
        "'Random: incl. animated' in Settings.[/dim]")
    pause()


SETTINGS = [
    ("frame", "Frame style", "choice", ["none", "rounded", "heavy", "double", "square"]),
    ("theme", "Colour theme", "theme", None),
    ("recolor", "Force my theme on ASCII", "bool", None),
    ("animate", "Line animation", "bool", None),
    ("clear_screen", "Clear screen first", "bool", None),
    ("greeting", "Greeting line", "bool", None),
    ("clock", "Date & time", "bool", None),
    ("storage", "Free storage", "bool", None),
    ("tagline", "Tagline", "text", None),
    ("random_slow", "Random: incl. animated", "bool", None),
]


def fmt_val(v):
    if isinstance(v, bool):
        return "[green]on[/green]" if v else "[red]off[/red]"
    return esc(v) if v != "" else "[dim]-[/dim]"


def settings_menu(engine, cfg):
    while True:
        cls()
        header("SETTINGS")
        if cfg["mode"] in ("ascii", "custom", "text"):
            engine.render(cfg, base=BANNER_DIR, preview=True)
            say("")
        for k, (key, label, _, _) in enumerate(SETTINGS, 1):
            say("[cyan]%2d[/cyan]. %-24s %s" % (k, esc(label), fmt_val(cfg[key])))
        say("[cyan] r[/cyan]. Reset to defaults")
        say("[cyan] 0[/cyan]. Back   [dim](changes apply to new sessions)[/dim]")
        c = ask("> ").lower()
        if c in ("0", "q", "b", ""):
            break
        if c == "r":
            for key in engine.DEFAULTS:
                if key not in ("mode", "python_banner", "ascii_banner", "text", "font"):
                    cfg[key] = engine.DEFAULTS[key]
        elif c.isdigit() and 1 <= int(c) <= len(SETTINGS):
            key, label, kind, choices = SETTINGS[int(c) - 1]
            if kind == "bool":
                cfg[key] = not cfg[key]
            elif kind == "choice":
                cfg[key] = choices[(choices.index(cfg[key]) + 1) % len(choices)] \
                    if cfg[key] in choices else choices[0]
            elif kind == "theme":
                t = pick_theme(engine, cfg)
                if t:
                    cfg[key] = t
            elif kind == "text":
                say("New %s [dim](Enter = clear)[/dim]" % esc(label.lower()))
                cfg[key] = ask("> ")
        engine.save_config(cfg, BANNER_DIR)


def preview_current(engine, cfg):
    cls()
    engine.render(cfg, base=BANNER_DIR, preview=True, isolate=True)
    pause()


def remove_menu(engine, cfg):
    changed = remove_hooks()
    say("\n[bold red]Banner removed[/bold red] from: " +
        (", ".join(esc(f.name) for f in changed) or "(nothing was installed)"))
    say("Also delete banner files and settings in ~/.my_bin/Banner? [y/N]")
    if ask("> ").lower() in ("y", "yes"):
        purge_files()
        say("[red]Files deleted.[/red]")
        pause()
        raise Quit
    pause()


def purge_files():
    if BANNER_DIR.exists() and SRC.resolve() != BANNER_DIR.resolve():
        shutil.rmtree(BANNER_DIR, ignore_errors=True)
    elif BANNER_DIR.exists():                # running from inside it: keep this script
        for p in BANNER_DIR.iterdir():
            if p.name != "setup-banner.py":
                shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink()


def _c(code, text):
    if sys.stdout.isatty() and not os.environ.get("NO_COLOR"):
        return "\033[%sm%s\033[0m" % (code, text)
    return text


def read_user():
    try:
        with open(HOME / ".my_bin" / "User" / "user_info.json", encoding="utf-8") as f:
            d = json.load(f)
        return d.get("name") or d.get("username"), d.get("banner_title")
    except Exception:
        return None, None


def usage_text():
    h, k = (lambda t: _c("1;36", t)), (lambda t: _c("1;33", t))
    return "\n".join([
        _c("1;32", "TERMUX BANNER - cheat sheet"),
        "",
        h("OPEN THE MENU"),
        "  python setup-banner.py",
        "",
        h("INSIDE A BANNER BROWSER"),
        "  " + k("Enter") + " next    " + k("p") + " previous    " + k("12") + " jump to number 12",
        "  " + k("s") + " select + install    " + k("q") + " back",
        "",
        h("COMMANDS"),
        "  " + k("--info") + "            what this tool is, what is installed, your settings",
        "  " + k("--usage") + "           this cheat sheet",
        "  " + k("--status") + "          short status",
        "  " + k("--list [WHAT]") + "     python | animated | ascii | themes | fonts",
        "  " + k("--use NAME") + "        switch banner by name (file name or title)",
        "  " + k("--preview NAME") + "    show a banner now, without installing",
        "  " + k("--random") + "          a different banner on every launch",
        "  " + k("--apply") + "           re-install the startup hook (uses saved settings)",
        "  " + k("--shells a,b") + "      with --apply: bash,zsh,fish (default: login shell)",
        "  " + k("--remove") + "          stop showing the banner (settings kept)",
        "  " + k("--purge") + "           remove it and delete ~/.my_bin/Banner",
        "  " + k("--help") + ", " + k("--version"),
        "",
        h("EXAMPLES"),
        "  python setup-banner.py --list animated",
        "  python setup-banner.py --preview anim_radar",
        "  python setup-banner.py --use dash_system",
        "  python setup-banner.py --use logo_termux_compact",
        "  python ~/.my_bin/Banner/termux-banner.py --force --debug   (test it now)",
        "",
        h("THREE KINDS OF BANNERS (one folder each)"),
        "  python_banners/    static scripts: dashboards, nature, colour, hacker",
        "  animated_banners/  play for ~1-1.5 s: htop, radar, matrix, fire ...",
        "  ascii_banners/     .txt / .json art: logos, badges, patterns, scenes",
        "",
        h("ADD YOUR OWN"),
        "  .py script  -> python_banners/ or animated_banners/",
        "  .txt / .json -> ascii_banners/   (see ascii_banners/_how_to_add.md)",
        "  then run:  python setup-banner.py   and pick it from the menu",
        "",
        h("SETTINGS FILE"),
        "  ~/.my_bin/Banner/config.json   (edit by menu 7, or by hand)",
        "  ~/.my_bin/User/user_info.json  {\"name\": ..., \"title\": ...} used in greetings",
    ])


def info_text(engine, base, cfg):
    files = hooked_files()
    items = engine.load_ascii(base)
    name, title = read_user()
    onoff = lambda v: "on" if v else "off"
    info_bits = [n for n, key in (("greeting", "greeting"), ("clock", "clock"),
                                  ("storage", "storage")) if cfg[key]]
    if cfg["tagline"]:
        info_bits.append("tagline")
    L = [
        _c("1;32", "TERMUX BANNER v%s" % VERSION) + " - a banner for every Termux session",
        "",
        _c("1;36", "STATUS"),
        "  Installed  : " + ("yes - active in " + ", ".join(f.name for f in files)
                             if files else "no  (run: python setup-banner.py)"),
        "  Banner     : " + describe(engine, cfg, base),
        "  Look       : frame %s, theme %s, animation %s, clear screen %s" % (
            cfg["frame"], cfg["theme"], onoff(cfg["animate"]), onoff(cfg["clear_screen"])),
        "  Info line  : " + (", ".join(info_bits) or "off"),
        "  Your data  : " + ("name %s, banner_title %s" % (name or "-", title or "(not set)") if (name or title) else
                             "~/.my_bin/User/user_info.json not found (greets USER)"),
        "  Files      : " + str(BANNER_DIR),
        "",
        _c("1;36", "BANNERS YOU HAVE"),
        "  Python    %3d   python_banners/    static: dashboards, nature, colour, hacker"
        % len(engine.list_scripts("python", base)),
        "  Animated  %3d   animated_banners/  ~1-1.5 s: htop, radar, matrix, fire ..."
        % len(engine.list_scripts("animated", base)),
        "  ASCII     %3d   ascii_banners/     logos, badges, patterns, scenes (.txt/.json)"
        % len(items),
        "  Text banner     big letters from any text (%d figlet fonts)" % len(engine.available_fonts()),
        "  Custom          paste your own art, or load it from a file",
        "  Random          a different banner at every launch",
        "",
        _c("1;36", "HOW IT WORKS"),
        "  1. This manager copies the banners to ~/.my_bin/Banner and adds a small,",
        "     clearly marked block to your shell rc file (a backup is kept).",
        "  2. Every new Termux session runs ~/.my_bin/Banner/termux-banner.py.",
        "  3. It reads config.json and prints your banner. Any error is swallowed,",
        "     so it can never break your shell.",
        "",
        _c("1;36", "NEXT STEPS"),
        "  python setup-banner.py            open the menu",
        "  python setup-banner.py --usage    command cheat sheet",
        "  python setup-banner.py --list     see every banner name",
    ]
    return "\n".join(L)


def help_screen(engine, cfg):
    cls()
    print(usage_text())
    pause()


def list_banners(engine, base, what):
    what = (what or "all").lower()
    out = []

    def block(title, rows):
        out.append(_c("1;36", "%s (%d)" % (title, len(rows))))
        for i, (key, label) in enumerate(rows, 1):
            out.append("  %3d. %-30s %s" % (i, key, label))
        out.append("")

    if what in ("all", "python"):
        block("PYTHON  -> --use NAME", [(f[:-3], engine.banner_label(f))
                                         for f in engine.list_scripts("python", base)])
    if what in ("all", "animated"):
        block("ANIMATED  -> --use NAME", [(f[:-3], engine.banner_label(f))
                                           for f in engine.list_scripts("animated", base)])
    if what in ("all", "ascii"):
        block("ASCII  -> --use NAME", [(it["id"].replace(".txt", ""), it["name"])
                                        for it in engine.load_ascii(base)])
    if what == "themes":
        block("THEMES", [(t, "") for t in engine.THEMES])
    if what == "fonts":
        fonts = engine.available_fonts()
        block("FONTS", [(f, "") for f in fonts] if fonts else [("(none)", "pip install pyfiglet")])
    if not out:
        return "Unknown list '%s'. Use: python, animated, ascii, themes, fonts" % what
    return "\n".join(out).rstrip()


def resolve_banner(engine, base, name):
    """Find a banner by file name, title or part of it -> (config updates, label)."""
    q = name.strip().lower()
    qs = q.replace(" ", "_")
    cands = []
    for kind, key in (("python", "python_banner"), ("animated", "animated_banner")):
        for f in engine.list_scripts(kind, base):
            label = engine.banner_label(f)
            keys = [f.lower(), f[:-3].lower(),
                    label.lower().replace(": ", "_").replace(" ", "_")]
            cands.append(({"mode": kind, key: f}, keys, "%s [%s]" % (label, kind)))
    for it in engine.load_ascii(base):
        keys = [it["id"].lower(), it["id"].rsplit(".", 1)[0].lower(),
                it["name"].lower().replace(": ", "_").replace(" ", "_")]
        cands.append(({"mode": "ascii", "ascii_banner": it["id"]}, keys, "%s [ascii]" % it["name"]))
    hit = [c for c in cands if q in c[1] or qs in c[1]]
    if not hit:
        hit = [c for c in cands if any(qs in k for k in c[1])]
    if len(hit) == 1:
        return hit[0][0], hit[0][2]
    if not hit:
        print("No banner matches '%s'. Try:  python setup-banner.py --list" % name)
    else:
        print("'%s' matches %d banners - be more specific:" % (name, len(hit)))
        for c in hit[:12]:
            print("  " + c[1][1] + "   " + c[2])
    return None, None


def status(engine, base, cfg):
    files = hooked_files()
    print(_c("1;32", "Termux Banner v%s" % VERSION))
    print("Banner     : " + describe(engine, cfg, base))
    print("Hooked in  : " + (", ".join(f.name for f in files) or "not installed"))
    print("Files      : " + str(BANNER_DIR))
    print("Banners    : %d python, %d animated, %d ascii" % (
        len(engine.list_scripts("python", base)), len(engine.list_scripts("animated", base)),
        len(engine.load_ascii(base))))


def main_menu(engine, cfg):
    cls()
    header("TERMUX BANNER MANAGER  v" + VERSION)
    active = bool(hooked_files())
    say("Current: [bold]%s[/bold]  %s\n" % (
        esc(describe(engine, cfg)),
        "[green](active)[/green]" if active else "[yellow](not installed)[/yellow]"))
    rows = [
        ("1", "Python banners (%d)" % len(engine.list_scripts("python", BANNER_DIR))),
        ("2", "ASCII banners (%d)" % len(engine.load_ascii(BANNER_DIR))),
        ("3", "Animated banners (%d)" % len(engine.list_scripts("animated", BANNER_DIR))),
        ("4", "Text banner (big letters)"),
        ("5", "Custom banner (paste / file)"),
        ("6", "Random banner every launch"),
        ("7", "Settings"),
        ("8", "Preview current banner"),
        ("9", "Remove banner"),
        ("?", "Help / cheat sheet"),
        ("0", "Exit"),
    ]
    for k, label in rows:
        say("[cyan]%s[/cyan]. %s" % (k, label))
    c = ask("\nSelect > ")
    actions = {"1": pick_python, "2": pick_ascii, "3": pick_animated, "4": make_text_banner,
               "5": custom_banner, "6": random_mode, "7": settings_menu,
               "8": preview_current, "9": remove_menu, "?": help_screen, "h": help_screen}
    if c in ("0", "q", "exit"):
        return False
    if c in actions:
        actions[c](engine, cfg)
    return True


def interactive(engine):
    try:
        while True:
            cfg = engine.load_config(BANNER_DIR)     # re-read: actions may change it
            if not main_menu(engine, cfg):
                break
    except (Quit, KeyboardInterrupt):
        pass
    say("\n[dim]Bye![/dim]")


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(
        prog="setup-banner.py",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Termux Banner Manager v%s - pick a banner for every Termux session.\n"
                    "Run with no options to open the menu." % VERSION,
        epilog="New here?  --info explains what is installed, --usage is a cheat sheet.\n"
               "Examples:  --list python    --preview anim_radar    --use dash_system")
    ap.add_argument("--info", "-i", action="store_true",
                    help="what this tool is, what is installed, your settings")
    ap.add_argument("--usage", "-u", action="store_true", help="command cheat sheet")
    ap.add_argument("--status", action="store_true", help="short status")
    ap.add_argument("--list", nargs="?", const="all", metavar="WHAT",
                    help="list banners: python | animated | ascii | themes | fonts")
    ap.add_argument("--use", metavar="NAME", help="switch to a banner by name and install it")
    ap.add_argument("--preview", metavar="NAME", help="show a banner now (nothing is installed)")
    ap.add_argument("--random", action="store_true", help="random banner on every launch")
    ap.add_argument("--apply", action="store_true",
                    help="(re)install the startup hook with saved settings")
    ap.add_argument("--shells", metavar="LIST",
                    help="with --apply/--use/--random: bash,zsh,fish (default: your login shell)")
    ap.add_argument("--remove", action="store_true", help="stop showing the banner (keeps settings)")
    ap.add_argument("--purge", action="store_true",
                    help="remove the banner and delete ~/.my_bin/Banner")
    ap.add_argument("--version", action="version", version="Termux Banner v%s" % VERSION)
    args = ap.parse_args()

    if args.usage:
        print(usage_text())
        return
    if args.remove or args.purge:
        changed = remove_hooks()
        print("Removed from: " + (", ".join(f.name for f in changed) or "(nothing found)"))
        if args.purge:
            purge_files()
            print("Deleted " + str(BANNER_DIR))
        return

    # read-only commands: work before anything is installed, need no extra packages
    read_only = args.info or args.status or args.list is not None
    if read_only:
        base = BANNER_DIR if (BANNER_DIR / "termux-banner.py").is_file() else SRC
        spec = importlib.util.spec_from_file_location("tb_engine", base / "termux-banner.py")
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        cfg = engine.load_config(BANNER_DIR)
        if args.info:
            print(info_text(engine, base, cfg))
        elif args.status:
            status(engine, base, cfg)
        else:
            print(list_banners(engine, base, args.list))
        return

    ensure_deps()
    install_assets()
    engine = load_engine()
    cfg = engine.load_config(BANNER_DIR)
    shells = args.shells.split(",") if args.shells else None

    if args.use or args.preview:
        updates, label = resolve_banner(engine, BANNER_DIR, args.use or args.preview)
        if updates is None:
            sys.exit(2)
        cfg.update(updates)
        if args.preview:
            engine.render(cfg, base=BANNER_DIR, preview=True, isolate=True)
            print("\n(preview only - use --use %s to install it)" % (args.preview,))
        else:
            apply(engine, cfg, shells, show=False)
            say("[green]Installed:[/green] " + esc(label) +
                "\n[dim]Open a new session (or run: exec $SHELL) to see it.[/dim]")
    elif args.random:
        cfg["mode"] = "random"
        apply(engine, cfg, shells, show=False)
        say("[green]Random mode on.[/green] Include animated ones with the 'Random: incl. animated' setting.")
    elif args.apply:
        apply(engine, cfg, shells, show=False)
        say("[green]Applied:[/green] " + esc(describe(engine, cfg)))
    else:
        interactive(engine)


if __name__ == "__main__":
    main()
