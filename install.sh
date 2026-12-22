#!/usr/bin/env bash
# Termux-Banner installer: sets up dependencies, then opens the banner manager.
#   bash install.sh                 first-time setup + menu
#   bash install.sh --apply         re-install the startup hook with saved settings
#   bash install.sh --help|--usage|--info|--list   read-only help (nothing is installed)
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
G='\033[1;32m'; Y='\033[1;33m'; R='\033[1;31m'; C='\033[1;36m'; N='\033[0m'
step() { printf "${C}[*]${N} %s\n" "$1"; }
warn() { printf "${Y}[!]${N} %s\n" "$1"; }
fail() { printf "${R}[x]${N} %s\n" "$1"; exit 1; }

command -v python >/dev/null 2>&1 || {
    command -v pkg >/dev/null 2>&1 && { step "Installing python"; pkg install -y python >/dev/null 2>&1 || true; }
}
command -v python >/dev/null 2>&1 || fail "python is not installed. In Termux run: pkg install python"

# read-only commands need no packages
case "${1:-}" in
    -h|--help|-u|--usage|-i|--info|--list|--status|--version|--remove|--purge)
        exec python "$DIR/setup-banner.py" "$@" ;;
esac

if command -v pkg >/dev/null 2>&1; then
    step "Updating package lists"
    pkg update -y >/dev/null 2>&1 || warn "pkg update failed (continuing)"
    step "Installing python and git"
    pkg install -y python git >/dev/null 2>&1 || warn "pkg install failed (continuing)"
else
    warn "'pkg' not found - not running inside Termux? Continuing anyway."
fi

step "Installing Python packages (rich, pyfiglet)"
python -m pip install --quiet --upgrade rich pyfiglet \
    || warn "pip install failed - the manager will retry, or run: pip install rich pyfiglet"

printf "${G}[+]${N} Ready. Starting the banner manager...\n"
exec python "$DIR/setup-banner.py" "$@"
