#!/bin/bash
#
# UltraFinder - Linux Source Runner
# Ultimate File Manager for Linux
#

set -e

# ============================================
# COLORS
# ============================================
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

# ============================================
# FUNCTIONS
# ============================================

print_header() {
    echo -e "${CYAN}"
    echo "╔═══════════════════════════════════════════════════════════╗"
    echo "║            UltraFinder - Linux Source Runner              ║"
    echo "╚═══════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
}

check_dependencies() {
    echo -e "${BLUE}[CHECK]${NC} Verifying dependencies..."

    # Check Python3
    if ! command -v python3 &> /dev/null; then
        echo -e "${RED}[ERROR]${NC} Python3 is not installed!"
        exit 1
    fi
    echo -e "${GREEN}[OK]${NC} Python3 $(python3 --version 2>&1 | awk '{print $2}')"

    # Check pip
    if ! command -v pip3 &> /dev/null && ! python3 -m pip --version &> /dev/null; then
        echo -e "${RED}[ERROR]${NC} pip is not installed!"
        exit 1
    fi
    echo -e "${GREEN}[OK]${NC} pip available"

    # Check rsync (optional but recommended)
    if ! command -v rsync &> /dev/null; then
        echo -e "${YELLOW}[WARN]${NC} rsync not found - smart copy will fall back to shutil"
        echo -e "${YELLOW}[WARN]${NC} Install it with: sudo pacman -S rsync (Debian/Ubuntu: sudo apt install rsync)"
    else
        echo -e "${GREEN}[OK]${NC} rsync $(rsync --version 2>&1 | head -1 | awk '{print $3}')"
    fi

    # Virtual environment HEALTH check (fixes the dead-launcher bug) WITHOUT
    # destructive cleanup: a venv built by a since-removed interpreter (e.g.
    # an uninstalled conda python) leaves dead bin/python symlinks. The old
    # script activated it and died at launch; an intermediate fix deleted and
    # rebuilt it in place. This version DELETES NOTHING: existing environments
    # are preserved as-is, and a broken/missing environment is handled by
    # creating a SEPARATE fresh one (.venv-fresh). The chosen interpreter is
    # invoked EXPLICITLY by path — no shell activation of a stale venv, so a
    # broken environment can never shadow the launch.
    venv_ok() {
        # Real capability check, not just interpreter existence:
        # PyQt6.QtWidgets (the app's toolkit) AND Pillow (thumbnails).
        local py="$1/bin/python"
        [ -x "$py" ] && "$py" -c "import PyQt6.QtWidgets, PIL" 2>/dev/null
    }

    PY=""
    if [ -d ".venv" ] && venv_ok ".venv"; then
        PY="$SCRIPT_DIR/.venv/bin/python"
    elif [ -d "venv" ] && venv_ok "venv"; then
        PY="$SCRIPT_DIR/venv/bin/python"
    else
        # Preserve whatever exists; use or create a separate fresh environment.
        if [ -d ".venv" ] || [ -d "venv" ]; then
            echo -e "${YELLOW}[FIX]${NC} Existing virtualenv is unusable (dead interpreter symlinks or missing deps) — leaving it in place and preparing .venv-fresh instead..."
        else
            echo -e "${YELLOW}[SETUP]${NC} No virtual environment found — creating .venv-fresh..."
        fi
        if venv_ok ".venv-fresh"; then
            PY="$SCRIPT_DIR/.venv-fresh/bin/python"
        else
            if ! python3 -m venv .venv-fresh; then
                echo -e "${RED}[ERROR]${NC} python3 -m venv failed — install venv support (Arch: python is stdlib; Debian: sudo apt install python3-venv)"
                exit 1
            fi
            echo -e "${YELLOW}[SETUP]${NC} Installing dependencies into .venv-fresh..."
            .venv-fresh/bin/python -m pip install -r requirements.txt -q
            if ! venv_ok ".venv-fresh"; then
                echo -e "${RED}[ERROR]${NC} Dependency install failed — run '.venv-fresh/bin/python -m pip install -r requirements.txt' to see the error"
                exit 1
            fi
            PY="$SCRIPT_DIR/.venv-fresh/bin/python"
        fi
    fi
    echo -e "${GREEN}[OK]${NC} Dependencies verified (interpreter: $PY)"
}

recover_hyprland_env() {
    # Hyprland session env recovery: when this script runs from a shell that
    # lives outside the compositor session (SSH, cron, an editor spawned
    # before Hyprland), the window-fix's IPC env vars can be missing even
    # though a Hyprland session is running. Recover them from the newest
    # instance directory under XDG_RUNTIME_DIR/hypr so hyprctl works.
    # Non-Hyprland systems have no hypr dir and are left untouched.
    if [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
        return 0
    fi
    local rt="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
    if [ ! -d "$rt/hypr" ]; then
        return 0
    fi
    # Newest instance dir that is actually alive (has its control socket).
    local inst="" inst_ts=0 d ts
    for d in "$rt"/hypr/*/; do
        [ -d "$d" ] || continue
        [ -S "${d}.socket.sock" ] || continue
        ts="$(stat -c %Y "$d" 2>/dev/null || echo 0)"
        if [ "$ts" -gt "$inst_ts" ]; then
            inst_ts="$ts"
            d="${d%/}"
            inst="${d##*/}"
        fi
    done
    if [ -z "$inst" ]; then
        return 0
    fi
    export HYPRLAND_INSTANCE_SIGNATURE="$inst"
    export XDG_CURRENT_DESKTOP="Hyprland"
    if [ -z "${WAYLAND_DISPLAY:-}" ]; then
        local wl="" cand
        for cand in "$rt"/wayland-*; do
            if [ -S "$cand" ]; then
                wl="${cand##*/}"
            fi
        done
        if [ -n "$wl" ]; then
            export WAYLAND_DISPLAY="$wl"
        fi
    fi
    if [ -z "${DISPLAY:-}" ]; then
        export DISPLAY=":0"
    fi
    echo -e "${GREEN}[OK]${NC} Recovered Hyprland session env (instance: $inst)"
    return 0
}

# ============================================
# MAIN EXECUTION
# ============================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

print_header

echo -e "${BLUE}[INFO]${NC} Working directory: $(pwd)"
echo ""

# Verification phase
echo -e "${CYAN}━━━ VERIFICATION PHASE ━━━${NC}"
check_dependencies
echo ""

# Launch phase — explicit interpreter path (no stale activation on PATH)
echo -e "${CYAN}━━━ LAUNCH PHASE ━━━${NC}"
recover_hyprland_env
echo -e "${GREEN}[START]${NC} Launching UltraFinder..."
echo ""

"$PY" src/main.py "$@"
