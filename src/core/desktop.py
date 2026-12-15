"""Desktop environment detection — compositor chrome vs app-drawn chrome.

Omarchy port of the window-fix doctrine: on Hyprland the compositor draws the
rounded corners/shadow and owns move/resize, so the window IS the panel (no
transparent margin, native startSystemMove/startSystemResize). Everywhere else
the app draws its own soft shadow inside a transparent margin and offers
edge-grab resize strips on the visible panel edge.
"""

import os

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


def is_wayland_session() -> bool:
    """True when running against a Wayland compositor (native, not XWayland)."""
    return bool(os.environ.get("WAYLAND_DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland")
