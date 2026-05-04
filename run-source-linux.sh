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
        echo -e "${YELLOW}[WARN]${NC} Install with: sudo apt install rsync"
    else
        echo -e "${GREEN}[OK]${NC} rsync $(rsync --version 2>&1 | head -1 | awk '{print $3}')"
    fi

    # Check/create virtual environment (.venv preferred, legacy venv supported)
    if [ -d ".venv" ]; then
        source .venv/bin/activate
    elif [ -d "venv" ]; then
        source venv/bin/activate
    else
        echo -e "${YELLOW}[SETUP]${NC} Creating virtual environment..."
        python3 -m venv .venv
        source .venv/bin/activate
        echo -e "${YELLOW}[SETUP]${NC} Installing dependencies..."
        pip install -r requirements.txt -q
    fi

    # Verify PyQt6 is installed
    if ! python3 -c "import PyQt6" 2>/dev/null; then
        echo -e "${YELLOW}[SETUP]${NC} Installing dependencies..."
        pip install -r requirements.txt -q
    fi
    echo -e "${GREEN}[OK]${NC} Dependencies verified"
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

# Launch phase
echo -e "${CYAN}━━━ LAUNCH PHASE ━━━${NC}"
echo -e "${GREEN}[START]${NC} Launching UltraFinder..."
echo ""

python3 src/main.py "$@"
