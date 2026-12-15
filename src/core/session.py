"""Session persistence — auto-save/restore tabs on quit/launch."""

import json
import os

from core.settings import Settings

# Session file location. ULTRAFINDER_CONFIG_DIR overrides (test isolation).
_SESSION_DIR = os.environ.get("ULTRAFINDER_CONFIG_DIR") or os.path.expanduser("~/.config/ultrafinder")
SESSION_FILE = os.path.join(_SESSION_DIR, "session.json")


def save_session(app):
    """Save current tab state for auto-restore on next launch."""
    if not Settings.instance().tabs.save_tabs_on_quit:
        return
    os.makedirs(os.path.dirname(SESSION_FILE), exist_ok=True)

    session = {"dual_pane": app._dual_pane, "show_hidden": app._show_hidden, "panels": []}

    for panel in [app.panel1, app.panel2]:
        panel_data = {
            "visible": panel.isVisible(),
            "tabs": [],
            "active_tab": panel.tab_bar.currentIndex(),
            "view_mode": panel._current_view_mode,
        }
        for tab in panel._tabs_data:
            panel_data["tabs"].append(
                {
                    "path": tab.path,
                    "view_mode": tab.view_mode,
                }
            )
        session["panels"].append(panel_data)

    with open(SESSION_FILE, "w") as f:
        json.dump(session, f, indent=2)


def restore_session(app) -> bool:
    """Restore previous tab state. Returns True if session was restored."""
    if not os.path.exists(SESSION_FILE):
        return False

    try:
        with open(SESSION_FILE, "r") as f:
            session = json.load(f)
    except (json.JSONDecodeError, OSError):
        return False

    panels = [app.panel1, app.panel2]

    for i, panel_data in enumerate(session.get("panels", [])):
        if i >= len(panels):
            break
        panel = panels[i]

        tabs = panel_data.get("tabs", [])
        if not tabs:
            continue

        # Navigate first tab (already exists from initialization)
        first = tabs[0]
        if os.path.isdir(first["path"]):
            panel.navigate_to(first["path"])
            if panel._tabs_data:
                panel._tabs_data[0].view_mode = first.get("view_mode", "miller")

        # Add remaining tabs
        for tab_info in tabs[1:]:
            if os.path.isdir(tab_info["path"]):
                panel.add_tab(tab_info["path"])

        # Set active tab
        active = panel_data.get("active_tab", 0)
        if 0 <= active < panel.tab_bar.count():
            panel.tab_bar.setCurrentIndex(active)

        # Set view mode
        panel.set_view_mode(panel_data.get("view_mode", "miller"))

    # Dual pane
    if session.get("dual_pane", False):
        app._toggle_dual_pane(True)

    # Hidden files
    if session.get("show_hidden", False):
        app._toggle_hidden(True)
        app._hidden_action.setChecked(True)

    return True
