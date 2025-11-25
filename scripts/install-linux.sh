#!/bin/bash
# ─── UltraFinder — Linux System Install ──────────────────────────
# Installs the compiled binary system-wide.
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
INSTALL_DIR="/opt/ultrafinder"
BIN_LINK="/usr/local/bin/ultrafinder"
DESKTOP_FILE="/usr/share/applications/ultrafinder.desktop"
ICON_DIR="/usr/share/icons/hicolor"

# Check for root/sudo
if [ "$EUID" -ne 0 ]; then
    echo "This script requires root privileges. Re-running with sudo..."
    exec sudo "$0" "$@"
fi

echo "═══════════════════════════════════════════════"
echo "  UltraFinder — System Installation"
echo "═══════════════════════════════════════════════"

# Check for compiled binary
DIST_DIR="$PROJECT_DIR/dist/ultrafinder"
if [ ! -f "$DIST_DIR/ultrafinder" ]; then
    echo "ERROR: Compiled binary not found at $DIST_DIR/ultrafinder"
    echo "Run ./scripts/build-linux.sh first."
    exit 1
fi

# Remove previous installation
if [ -d "$INSTALL_DIR" ]; then
    echo "[1/5] Removing previous installation..."
    rm -rf "$INSTALL_DIR"
fi

# Install binary
echo "[2/5] Installing to $INSTALL_DIR..."
cp -r "$DIST_DIR" "$INSTALL_DIR"
chmod +x "$INSTALL_DIR/ultrafinder"

# Create symlink
echo "[3/5] Creating symlink at $BIN_LINK..."
ln -sf "$INSTALL_DIR/ultrafinder" "$BIN_LINK"

# Install icons
echo "[4/5] Installing icons..."
for size in 48 64 128 256 512; do
    ICON_SRC="$PROJECT_DIR/resources/icons/ultrafinder-icon-${size}.png"
    if [ -f "$ICON_SRC" ]; then
        ICON_DST="$ICON_DIR/${size}x${size}/apps"
        mkdir -p "$ICON_DST"
        cp "$ICON_SRC" "$ICON_DST/ultrafinder.png"
    fi
done
# Fallback: use main icon.png
if [ -f "$PROJECT_DIR/resources/icons/icon.png" ]; then
    mkdir -p "$ICON_DIR/256x256/apps"
    cp "$PROJECT_DIR/resources/icons/icon.png" "$ICON_DIR/256x256/apps/ultrafinder.png"
fi
gtk-update-icon-cache "$ICON_DIR" 2>/dev/null || true

# Create desktop entry
echo "[5/5] Creating desktop entry..."
cat > "$DESKTOP_FILE" << 'DESKTOP'
[Desktop Entry]
Name=UltraFinder
Comment=Ultimate File Manager for Linux
Exec=ultrafinder %U
Icon=ultrafinder
Terminal=false
Type=Application
Categories=System;FileTools;FileManager;Utility;
MimeType=inode/directory;
Keywords=file;manager;finder;explorer;browser;
StartupNotify=true
StartupWMClass=ultrafinder
DESKTOP
chmod 644 "$DESKTOP_FILE"
update-desktop-database /usr/share/applications/ 2>/dev/null || true

echo ""
echo "  Installation complete!"
echo ""
echo "  Launch: ultrafinder"
echo "  Or find 'UltraFinder' in your application menu."
echo ""
