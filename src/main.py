#!/usr/bin/env python3
"""UltraFinder — Ultimate File Manager for Linux."""

import argparse
import os
import sys

# Add src to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import QApplication

from app import UltraFinderApp
from core.desktop import ensure_compositor_chrome
from core.settings import Settings
from core.themes import THEME_REGISTRY, build_palette, generate_qss, get_theme_names


def main():
    all_themes = get_theme_names()
    parser = argparse.ArgumentParser(description="UltraFinder — File Manager")
    parser.add_argument("--theme", choices=all_themes, default=None, help="UI theme (overrides saved preference)")
    parser.add_argument("--path", type=str, default=None, help="Initial directory to open")
    args = parser.parse_args()

    app = QApplication(sys.argv)
    app.setApplicationName("UltraFinder")
    # Unique desktop/app id: Wayland app_id + X11 WM_CLASS derive from this.
    # Keep lowercase-simple so Hyprland window rules can match class ^ultrafinder$.
    app.setDesktopFileName("ultrafinder")
    from __version__ import __version__

    app.setApplicationVersion(__version__)
    app.setOrganizationName("UltraFinder")

    # Initialize settings singleton (loads from disk)
    settings = Settings.instance()

    # Theme: CLI overrides persisted preference, default to neo-noir-glass
    theme = args.theme or settings.appearance.theme or "neo-noir-glass"

    # Apply dark palette (MUST come before stylesheet)
    palette = build_palette(theme)
    if palette:
        app.setPalette(palette)

    # Load stylesheet — generated from theme engine (falls back to QSS file)
    if theme in THEME_REGISTRY:
        app.setStyleSheet(generate_qss(theme))
    else:
        theme_file = f"{theme}.qss"
        theme_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "resources", "themes", theme_file)
        if os.path.exists(theme_path):
            with open(theme_path, "r") as f:
                app.setStyleSheet(f.read())

    # Hyprland sessions: install THIS app's compositor chrome rule before the
    # window maps (rounded corners, no decoration bar, no border). No-op
    # everywhere else — the app-chrome fallback is the out-of-the-box look.
    ensure_compositor_chrome()

    window = UltraFinderApp()

    # Apply persisted window opacity
    window.setWindowOpacity(settings.appearance.window_opacity)

    window.show()
    # External paths from CLI: same load behavior as a picker pick / drop —
    # navigate the active panel, never copy or move anything.
    if args.path and os.path.isdir(args.path):
        window.panel1.navigate_to(args.path)
        window.status.showMessage(f"Opened {args.path}", 3000)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
