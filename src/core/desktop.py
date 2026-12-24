"""Desktop environment detection — compositor chrome vs app-drawn chrome.

Omarchy port of the window-fix doctrine: on Hyprland the compositor draws the
rounded corners/shadow and owns move/resize, so the window IS the panel (no
transparent margin, native startSystemMove/startSystemResize). Everywhere else
the app draws its own soft shadow inside a transparent margin and offers
edge-grab resize strips on the visible panel edge.
"""

import os
import subprocess

# Panel geometry shared by both modes.
PANEL_RADIUS = 20  # px, matches RoundedContainer._radius (Hyprland window-rule rounding)

# App-chrome mode: transparent margin that hosts the painted soft shadow.
APP_MARGIN = 18  # px, matches GlassShadowFrame painting margin

# Grab strips sit ON the visible panel edge in app-chrome mode.
RESIZE_GRAB_WIDTH = 6  # px

# Window defaults (16:9, matches the monitors).
DEFAULT_WIDTH = 1600
DEFAULT_HEIGHT = 900


def detect_desktop(env: dict | None = None) -> str:
    """Return 'compositor' on Hyprland, else 'app'.

    env defaults to os.environ; pass a dict to test other desktops.
    """
    e = env if env is not None else os.environ
    if e.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "compositor"
    if "hyprland" in (e.get("XDG_CURRENT_DESKTOP") or "").lower():
        return "compositor"
    return "app"


def chrome_mode() -> str:
    """Chrome mode for this session: 'compositor' (Hyprland) or 'app'."""
    return detect_desktop()


def ensure_compositor_chrome(env: dict | None = None) -> bool:
    """Install THIS app's compositor chrome rule on Hyprland at startup.

    Hyprland's default presentation for a floating frameless window is a
    decoration bar, border and square corners — the "double chrome" look —
    unless a window rule says otherwise. Requiring every user to edit their
    compositor config would break the out-of-the-box contract, so the app
    installs its own live rule via `hyprctl eval` on Hyprland sessions.
    Session-scoped: re-applied on every launch (and after a compositor
    reload once the app is restarted).

    Silent no-op elsewhere: without hyprctl the app-chrome fallback renders
    the same look in-process (verified out of the box, e.g. on Ubuntu).

    Returns True when the rule was installed.
    """
    hyprland = detect_desktop(env) if env is not None else detect_desktop()
    if hyprland != "compositor":
        return False
    rule = (
        'hl.window_rule({ name = "ultrafinder-chrome", '
        'match = { class = "ultrafinder" }, float = true, '
        'size = "1600 900", rounding = 20, border_size = 0, '
        'no_blur = true, no_shadow = false, ["hyprbars:no_bar"] = true })'
    )
    try:
        result = subprocess.run(
            ["hyprctl", "eval", rule],
            capture_output=True,
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and "ok" in (result.stdout or "").lower()


def is_wayland_session() -> bool:
    """True when running against a Wayland compositor (native, not XWayland)."""
    return bool(os.environ.get("WAYLAND_DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland")
