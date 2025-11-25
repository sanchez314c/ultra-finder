#!/bin/bash
# ─── UltraFinder — Linux Build Script ────────────────────────────
# Builds a single-directory binary using PyInstaller with all CPU cores.
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

echo "═══════════════════════════════════════════════"
echo "  UltraFinder — Linux Build"
echo "═══════════════════════════════════════════════"

# Check dependencies
command -v python3 >/dev/null 2>&1 || { echo "ERROR: python3 not found"; exit 1; }
python3 -c "import PyInstaller" 2>/dev/null || { echo "Installing PyInstaller..."; pip install pyinstaller; }

# Clean previous build
echo "[1/4] Cleaning previous build..."
rm -rf build/ dist/

# PyInstaller handles parallel compilation internally
echo "[2/4] Building..."

# Build
echo "[3/4] Running PyInstaller..."
pyinstaller ultrafinder.spec \
    --noconfirm \
    2>&1 | tail -20

# Verify
if [ -f "dist/ultrafinder/ultrafinder" ]; then
    SIZE=$(du -sh dist/ultrafinder/ | cut -f1)
    echo "[4/4] Build successful!"
    echo ""
    echo "  Output: dist/ultrafinder/"
    echo "  Size:   $SIZE"
    echo "  Binary: dist/ultrafinder/ultrafinder"
    echo ""
    echo "  Run: ./dist/ultrafinder/ultrafinder"
    echo "  Install: sudo ./scripts/install-linux.sh"
else
    echo "ERROR: Build failed — binary not found"
    exit 1
fi
