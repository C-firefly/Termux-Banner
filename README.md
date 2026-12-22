# 🚀 Termux Banner

A fast, beautiful, fully customizable banner for every Termux session —
**27 Python banners, 22 animated banners, 58 ASCII banners**, big-letter text banners,
your own art, colour themes, frames, and a live info line. One small manager, one command to install.

```
╭─────────────────────────────╮
│ TERMUX BANNER MANAGER  v3.0 │
╰─────────────────────────────╯
1. Python banners (27)
2. ASCII banners (58)
3. Animated banners (22)
4. Text banner (big letters)
5. Custom banner (paste / file)
6. Random banner every launch
7. Settings
8. Preview current banner
9. Remove banner
?. Help / cheat sheet
0. Exit
```

---

## ⚙️ Install

```bash
pkg update && pkg install -y git
git clone https://github.com/C-firefly/Termux-Banner
cd Termux-Banner
bash install.sh
```

`install.sh` installs `python`, `rich` and `pyfiglet`, then opens the menu. Pick a banner,
open a new Termux session — done.

> Lost? Run **`python setup-banner.py --info`** (what is this / what is installed) or
> **`python setup-banner.py --usage`** (cheat sheet). Neither changes anything.

---

## 🧭 The three kinds of banners (one folder each)

| Folder | What's inside | Count | Notes |
|---|---|---|---|
| `python_banners/` | Python scripts that print a banner | 27 | Instant. Dashboards with real system info (storage / RAM / battery / clock / tips / todo), nature scenes, colour art, hacker looks. |
| `animated_banners/` | Python scripts that animate | 22 | Play in place for ~1–1.5 s and leave the last frame: htop-style live CPU bars, system scan, radar, matrix cascade, fire, plasma, rain, sunrise… |
| `ascii_banners/` | `.txt` / `.json` art files | 58 | Logos (TERMUX, ROOT, LINUX…), title logos drawn from *your* banner title, badges, patterns and pre-coloured scenes (mountains, city, planet, rocket, galaxy…). |

Plus: **Text banner** (any text in a figlet font), **Custom banner** (paste art or load a file)
and **Random** (a new banner on every launch).

Banners that greet you or show a title read `~/.my_bin/User/user_info.json` (see below).

---

## 🕹 Using the menu

| Key (main menu) | Action |
|---|---|
| `1` `2` `3` | Browse Python / ASCII / Animated banners |
| `4` | Text banner: type text → pick a font → pick a colour theme |
| `5` | Custom banner: load a file or paste art (finish with a line containing only `.`) |
| `6` | Random banner every launch |
| `7` | Settings |
| `8` | Preview the current banner |
| `9` | Remove the banner |
| `?` | Cheat sheet |

**Inside a banner browser:** `Enter` next · `p` previous · a number to jump · `s` select & install · `q` back.

---

## ⌨️ Command line

Everything the menu does is also available as a command:

```bash
python setup-banner.py                 # open the menu
python setup-banner.py --help          # every option
python setup-banner.py --info          # what this tool is, what's installed, your settings
python setup-banner.py --usage         # cheat sheet
```

| Option | What it does |
|---|---|
| `--info`, `-i` | Overview: status, current banner, counts per folder, how it works |
| `--usage`, `-u` | Cheat sheet: keys, commands, examples |
| `--status` | Short status |
| `--list [WHAT]` | List names: `python`, `animated`, `ascii`, `themes`, `fonts` (no argument = all banners) |
| `--use NAME` | Switch to a banner and install it. NAME = file name or title, partial is fine if unique |
| `--preview NAME` | Show a banner now, install nothing |
| `--random` | Random banner on every launch |
| `--apply` | Re-install the startup hook with your saved settings |
| `--shells bash,zsh,fish` | With `--apply` / `--use` / `--random`: choose shells (default: your login shell) |
| `--remove` | Stop showing the banner (settings are kept) |
| `--purge` | Remove the banner **and** delete `~/.my_bin/Banner` |
| `--version` | Version |

Examples:

```bash
python setup-banner.py --list animated
python setup-banner.py --preview anim_radar
python setup-banner.py --use dash_system
python setup-banner.py --use logo_termux_compact
python ~/.my_bin/Banner/termux-banner.py --force --debug      # test the real thing
```

`bash install.sh --help|--usage|--info|--list` also work (read-only, no packages installed).

---

## 🎛 Settings (menu 7)

| Setting | What it does |
|---|---|
| Frame style | none / rounded / heavy / double / square (text, custom and ASCII banners) |
| Colour theme | gradient for text, custom and plain ASCII banners (22 themes: matrix, fire, ocean, neon, sunset, rainbow, cyberpunk, toxic, …) |
| Force my theme on ASCII | ignore each ASCII banner's own colours and use your theme |
| Line animation | reveal text/ASCII banners line by line |
| Clear screen first | clears Termux's welcome message before the banner |
| Greeting / Date & time / Free storage | parts of the info line under the banner |
| Tagline | any short text |
| Random: incl. animated | let Random mode also pick animated banners (off by default so startup stays instant) |

Settings live in `~/.my_bin/Banner/config.json`.

---

## ➕ Add your own banners

Drop the file in the matching folder, run `python setup-banner.py`, and pick it from the menu
(new files are copied automatically).

### Python banner → `python_banners/` (or `animated_banners/` if it animates)

Any script that prints something. Use `rich` like the built-in ones:

```python
from rich.console import Console
Console().print("[bold green]Hello from my banner[/]", justify="center")
```

Tip: the animated banners use a tiny `play(frames, delay)` helper that redraws in place —
open any `anim_*.py` to copy it.

### ASCII banner → `ascii_banners/`

One banner per `.txt` file. Optional header lines at the top:

```
#!name My Banner       shown in the menu
#!theme fire           matrix, neon, fire, ocean, sunset, rainbow, cyberpunk, toxic, ...
#!frame none           never put a frame around this one
#!markup               the art uses Rich markup such as [#ff5f87]x[/]
(your art starts here)
```

No header is fine — the art is coloured with your theme. Many banners in one file? Use `.json`:

```json
{"banners": [
  {"name": "Hi", "theme": "ocean", "art": "line1\nline2"},
  "[bold green]a plain string is Rich markup[/]"
]}
```

Files starting with `_` or `.` are ignored. Details: `ascii_banners/_how_to_add.md`.
Keep art under ~38 columns for phones.

---

## 👤 Your name & banner title

If `~/.my_bin/User/user_info.json` exists it is used by the greeting and the banners:

```json
{ "name": "YourName", "banner_title": "ANY WORD YOU WANT SHOWN", "device_name": "My Phone" }
```

| Key | Used for |
|---|---|
| `name` (or older `username`) | the greeting ("Good morning, …") and name banners |
| `banner_title` | the word shown by title banners (default text of the Text banner, the `logo_title_*` and `badge_*_title` ASCII banners, and the Python/animated banners that print a title). Not set → `TERMUX` |
| `device_name` | shown by the hacker and dashboard banners |

**Keeping a word private:** this project never reads a `"title"` key and never stores your word in any banner
file. A word only appears on screen if you put it in `banner_title` yourself. Title logos are *drawn at launch*
from that value, so nothing is hard-coded.

---

## 🔧 How it works

1. `setup-banner.py` copies the banners to `~/.my_bin/Banner/` and adds a small block, between
   `# >>> termux-banner >>>` markers, to your shell's rc file (`.bashrc`, `.zshrc` or fish config).
   Each rc file is backed up once as `*.tb-backup`.
2. Every new session runs `~/.my_bin/Banner/termux-banner.py` (interactive terminals only).
3. It reads `config.json` and prints the banner. **Any error is swallowed**, so a broken banner can never break your shell
   (use `--debug` to see errors).
4. For **zsh** the block is placed at the *top* of `.zshrc`, which is what Powerlevel10k's instant prompt expects.

### Project layout

```
Termux-Banner/
├── install.sh            dependency installer + launcher
├── setup-banner.py       the manager (menu, CLI, install/remove)
├── termux-banner.py      the runtime your shell runs on startup
├── python_banners/       27 static Python banners
├── animated_banners/     22 animated Python banners
├── ascii_banners/        .txt / .json banners (+ _how_to_add.md)
└── README.md
```

Installed copy (what your shell uses): `~/.my_bin/Banner/` — same folders plus `config.json` and `custom_banner.txt`.

---

## 🧹 Uninstall

```bash
python setup-banner.py --remove     # stop showing the banner, keep settings
python setup-banner.py --purge      # also delete ~/.my_bin/Banner
```

---

## 🛠 Troubleshooting

| Problem | Fix |
|---|---|
| Nothing shows in a new session | `python setup-banner.py --status`; then `python ~/.my_bin/Banner/termux-banner.py --force --debug` shows the error |
| Banner shows twice | You installed into two shells and one starts the other (`exec zsh` in `.bashrc`). Run `python setup-banner.py --apply` to reinstall for just your login shell |
| Powerlevel10k warning | The zsh block already sits above the instant prompt; re-run `--apply` if you edited `.zshrc` |
| Termux welcome text flashes first | Keep *Clear screen first* on, or `touch ~/.hushlogin` |
| Startup feels slow | Use a Python or ASCII banner instead of an animated one; keep *Random: incl. animated* off |
| Big letters too wide | Text banners fall back to smaller fonts automatically; try shorter text |
| Colours look wrong | Your terminal needs 256-colour/truecolor; Termux does. Try `--preview color_palette` |
| Battery / RAM / network missing in dashboards | Android decides what Termux may read; those lines are skipped silently |
| Different shell than your login shell | `python setup-banner.py --apply --shells bash,zsh` |

---

## 🔄 Replacing an older version

Run `bash install.sh` again. The old startup block is replaced automatically (so the banner never shows twice),
and files shipped by older versions are removed from `~/.my_bin/Banner`. Your own banners and settings are kept.
