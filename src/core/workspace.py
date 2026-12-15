"""Workspace save/restore — named session snapshots."""

import json
import os


class WorkspaceManager:
    """Saves and restores named workspace snapshots (tabs + paths)."""

    _instance = None
    WORKSPACE_DIR = os.environ.get("ULTRAFINDER_CONFIG_DIR") or os.path.expanduser("~/.config/ultrafinder")
    WORKSPACE_DIR = os.path.join(WORKSPACE_DIR, "workspaces")

    @classmethod
    def instance(cls) -> "WorkspaceManager":
        if cls._instance is None:
            cls._instance = WorkspaceManager()
        return cls._instance

    def __init__(self):
        if WorkspaceManager._instance is not None:
            raise RuntimeError("Use WorkspaceManager.instance()")
        os.makedirs(self.WORKSPACE_DIR, exist_ok=True)
        WorkspaceManager._instance = self

    def save(self, name: str, app):
        """Save the current window state as a named workspace."""
        workspace = {"name": name, "panels": []}

        for panel in [app.panel1, app.panel2]:
            panel_data = {
                "visible": panel.isVisible(),
                "tabs": [],
                "view_mode": panel._current_view_mode,
            }
            for tab in panel._tabs_data:
                panel_data["tabs"].append(
                    {
                        "path": tab.path,
                        "view_mode": tab.view_mode,
                    }
                )
            panel_data["active_tab"] = panel.tab_bar.currentIndex()
            workspace["panels"].append(panel_data)

        workspace["dual_pane"] = app._dual_pane

        filepath = os.path.join(self.WORKSPACE_DIR, f"{name}.json")
        with open(filepath, "w") as f:
            json.dump(workspace, f, indent=2)

    def load(self, name: str, app):
        """Restore a saved workspace."""
        filepath = os.path.join(self.WORKSPACE_DIR, f"{name}.json")
        if not os.path.exists(filepath):
            return

        try:
            with open(filepath, "r") as f:
                workspace = json.load(f)
        except (json.JSONDecodeError, OSError):
            return

        panels = [app.panel1, app.panel2]

        for i, panel_data in enumerate(workspace.get("panels", [])):
            if i >= len(panels):
                break
            panel = panels[i]

            # Clear existing tabs
            while panel.tab_bar.count() > 1:
                panel._tabs_data.pop()
                panel.tab_bar.removeTab(panel.tab_bar.count() - 1)

            # Load tabs
            tabs = panel_data.get("tabs", [])
            if tabs:
                # Navigate first tab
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
            view_mode = panel_data.get("view_mode", "miller")
            panel.set_view_mode(view_mode)

        # Dual pane state
        dual = workspace.get("dual_pane", False)
        if dual and not app._dual_pane:
            app._toggle_dual_pane(True)
        elif not dual and app._dual_pane:
            app._toggle_dual_pane(False)

    def list_workspaces(self) -> list[str]:
        """Return names of all saved workspaces."""
        names = []
        try:
            entries = sorted(os.listdir(self.WORKSPACE_DIR))
        except OSError:
            return names
        for f in entries:
            if f.endswith(".json"):
                names.append(f[:-5])
        return names

    def delete(self, name: str):
        """Delete a saved workspace."""
        filepath = os.path.join(self.WORKSPACE_DIR, f"{name}.json")
        if os.path.exists(filepath):
            os.remove(filepath)
