"""Settings singleton — persistent user preferences with change signals."""

import json
import os
from dataclasses import asdict, dataclass, field

from PyQt6.QtCore import QObject, pyqtSignal

# Default keyboard shortcuts
DEFAULT_SHORTCUTS = {
    "new_tab": "Ctrl+T",
    "close_tab": "Ctrl+W",
    "reopen_tab": "Ctrl+Shift+T",
    "new_window": "Ctrl+N",
    "quit": "Ctrl+Q",
    "cut": "Ctrl+X",
    "copy": "Ctrl+C",
    "paste": "Ctrl+V",
    "select_all": "Ctrl+A",
    "miller_view": "Ctrl+3",
    "list_view": "Ctrl+2",
    "icon_view": "Ctrl+1",
    "toggle_hidden": "Ctrl+H",
    "toggle_dual_pane": "Ctrl+Shift+D",
    "refresh": "F5",
    "command_palette": "Ctrl+Shift+P",
    "go_back": "Alt+Left",
    "go_forward": "Alt+Right",
    "go_up": "Alt+Up",
    "go_home": "Alt+Home",
    "rename": "F2",
    "preferences": "Ctrl+,",
}

# Default context menu item visibility
DEFAULT_CONTEXT_MENU_ITEMS = {
    "open": {"visible": True, "shortcut": ""},
    "open_with": {"visible": True, "shortcut": ""},
    "open_in_new_tab": {"visible": True, "shortcut": ""},
    "open_in_new_window": {"visible": False, "shortcut": ""},
    "cut": {"visible": True, "shortcut": "Ctrl+X"},
    "copy": {"visible": True, "shortcut": "Ctrl+C"},
    "paste": {"visible": True, "shortcut": "Ctrl+V"},
    "copy_path": {"visible": True, "shortcut": ""},
    "move_to": {"visible": True, "shortcut": ""},
    "copy_to": {"visible": True, "shortcut": ""},
    "new_file": {"visible": True, "shortcut": ""},
    "new_folder": {"visible": True, "shortcut": ""},
    "rename": {"visible": True, "shortcut": "F2"},
    "make_symlink": {"visible": True, "shortcut": ""},
    "move_to_trash": {"visible": True, "shortcut": ""},
    "delete_permanently": {"visible": True, "shortcut": ""},
    "new_terminal_here": {"visible": True, "shortcut": ""},
    "launch_as_admin": {"visible": True, "shortcut": ""},
    "properties": {"visible": True, "shortcut": ""},
    "refresh": {"visible": True, "shortcut": "F5"},
}


@dataclass
class FeaturesSettings:
    cut_and_paste_enabled: bool = True
    copy_paste_queue_enabled: bool = True
    folders_on_top: bool = True
    auto_refresh_on_go_back: bool = True
    auto_adjust_column_width: bool = True
    auto_open_folder_on_hover: bool = False
    path_bar_context_menu: bool = True
    show_path_bar: bool = True
    show_hidden_files: bool = False


@dataclass
class AppearanceSettings:
    theme: str = "neo-noir-glass"
    window_opacity: float = 1.0
    show_colored_sidebar_icons: bool = True
    show_label_colors: bool = True
    default_view_mode: str = "miller"
    show_icons_in_miller: bool = True
    show_tab_index: bool = False
    expand_tabs: bool = False
    preview_thumbnail_size: int = 280
    glass_transparency: float = 0.0


@dataclass
class KeyboardSettings:
    enter_opens_selection: bool = True
    rename_shortcut: str = "F2"
    backspace_goes_back: bool = True
    delete_moves_to_trash: bool = True
    ctrl_number_switches_tab: bool = True
    custom_shortcuts: dict = field(default_factory=lambda: dict(DEFAULT_SHORTCUTS))


@dataclass
class TabsSettings:
    show_tab_index: bool = False
    expand_tabs_to_fill: bool = False
    save_tabs_on_quit: bool = True
    external_open_in_new_window: bool = False
    middle_click_tab_bar_new_tab: bool = True


@dataclass
class DualPanelSettings:
    toggle_shortcut: str = "Ctrl+Shift+D"
    move_to_other_panel_shortcut: str = "Ctrl+Shift+M"
    show_second_sidebar: bool = False
    middle_click_sidebar_opens_second: bool = True
    ctrl_click_sidebar_opens_second: bool = True


@dataclass
class OtherSettings:
    start_at_login: bool = False
    preferred_terminal: str = "auto"
    copy_path_default_format: str = "posix"
    confirm_delete: bool = True
    confirm_trash: bool = False


@dataclass
class SettingsData:
    features: FeaturesSettings = field(default_factory=FeaturesSettings)
    appearance: AppearanceSettings = field(default_factory=AppearanceSettings)
    keyboard: KeyboardSettings = field(default_factory=KeyboardSettings)
    tabs: TabsSettings = field(default_factory=TabsSettings)
    dual_panel: DualPanelSettings = field(default_factory=DualPanelSettings)
    other: OtherSettings = field(default_factory=OtherSettings)
    context_menu_items: dict = field(default_factory=lambda: _deep_copy_dict(DEFAULT_CONTEXT_MENU_ITEMS))
    custom_favorites: list = field(default_factory=list)  # [{"label": str, "path": str}, ...]
    bookmark_groups: list = field(
        default_factory=list
    )  # [{"name": str, "bookmarks": [{"label": str, "path": str}, ...], "expanded": bool}, ...]


def _deep_copy_dict(d: dict) -> dict:
    return json.loads(json.dumps(d))


# Config location. ULTRAFINDER_CONFIG_DIR overrides (used by tests to run
# with fully isolated settings; must be set before first import).
SETTINGS_DIR = os.environ.get("ULTRAFINDER_CONFIG_DIR") or os.path.expanduser("~/.config/ultrafinder")
SETTINGS_FILE = os.path.join(SETTINGS_DIR, "settings.json")


class Settings(QObject):
    """Singleton settings manager with JSON persistence and change signals."""

    settings_changed = pyqtSignal()
    theme_changed = pyqtSignal(str)
    opacity_changed = pyqtSignal(float)
    shortcuts_changed = pyqtSignal()
    folders_on_top_changed = pyqtSignal(bool)
    show_path_bar_changed = pyqtSignal(bool)
    show_hidden_changed = pyqtSignal(bool)
    tab_display_changed = pyqtSignal()
    context_menu_changed = pyqtSignal()
    glass_transparency_changed = pyqtSignal(float)

    _instance = None

    @classmethod
    def instance(cls) -> "Settings":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        if Settings._instance is not None:
            raise RuntimeError("Use Settings.instance()")
        super().__init__()
        self._data = SettingsData()
        self.load()

    @property
    def data(self) -> SettingsData:
        return self._data

    # --- Convenience accessors ---

    @property
    def features(self) -> FeaturesSettings:
        return self._data.features

    @property
    def appearance(self) -> AppearanceSettings:
        return self._data.appearance

    @property
    def keyboard(self) -> KeyboardSettings:
        return self._data.keyboard

    @property
    def tabs(self) -> TabsSettings:
        return self._data.tabs

    @property
    def dual_panel(self) -> DualPanelSettings:
        return self._data.dual_panel

    @property
    def other(self) -> OtherSettings:
        return self._data.other

    @property
    def context_menu(self) -> dict:
        return self._data.context_menu_items

    def shortcut(self, action: str) -> str:
        return self._data.keyboard.custom_shortcuts.get(action, DEFAULT_SHORTCUTS.get(action, ""))

    # --- Persistence ---

    def load(self):
        if not os.path.exists(SETTINGS_FILE):
            return
        try:
            with open(SETTINGS_FILE, "r") as f:
                raw = json.load(f)
        except (json.JSONDecodeError, OSError):
            return

        self._apply_dict(raw)

    def save(self):
        os.makedirs(SETTINGS_DIR, exist_ok=True)
        data = self._to_dict()
        try:
            with open(SETTINGS_FILE, "w") as f:
                json.dump(data, f, indent=2)
        except OSError:
            pass

    def _to_dict(self) -> dict:
        return {
            "features": asdict(self._data.features),
            "appearance": asdict(self._data.appearance),
            "keyboard": asdict(self._data.keyboard),
            "tabs": asdict(self._data.tabs),
            "dual_panel": asdict(self._data.dual_panel),
            "other": asdict(self._data.other),
            "context_menu_items": self._data.context_menu_items,
            "custom_favorites": self._data.custom_favorites,
            "bookmark_groups": self._data.bookmark_groups,
        }

    def _apply_dict(self, raw: dict):
        if "features" in raw:
            self._update_dataclass(self._data.features, raw["features"])
        if "appearance" in raw:
            self._update_dataclass(self._data.appearance, raw["appearance"])
        if "keyboard" in raw:
            kb = raw["keyboard"]
            if "custom_shortcuts" in kb:
                merged = dict(DEFAULT_SHORTCUTS)
                merged.update(kb["custom_shortcuts"])
                kb["custom_shortcuts"] = merged
            self._update_dataclass(self._data.keyboard, kb)
        if "tabs" in raw:
            self._update_dataclass(self._data.tabs, raw["tabs"])
        if "dual_panel" in raw:
            self._update_dataclass(self._data.dual_panel, raw["dual_panel"])
        if "other" in raw:
            self._update_dataclass(self._data.other, raw["other"])
        if "context_menu_items" in raw:
            for key, val in raw["context_menu_items"].items():
                if key in self._data.context_menu_items:
                    self._data.context_menu_items[key].update(val)
        if "custom_favorites" in raw and isinstance(raw["custom_favorites"], list):
            self._data.custom_favorites = raw["custom_favorites"]
        if "bookmark_groups" in raw and isinstance(raw["bookmark_groups"], list):
            self._data.bookmark_groups = raw["bookmark_groups"]

    @staticmethod
    def _update_dataclass(obj, data: dict):
        for key, val in data.items():
            if hasattr(obj, key):
                setattr(obj, key, val)

    # --- Apply + emit ---

    def apply(self, old_data: dict | None = None):
        """Save and emit change signals. old_data is _to_dict() snapshot from before changes."""
        self.save()

        if old_data:
            new_data = self._to_dict()
            if old_data.get("appearance", {}).get("theme") != new_data.get("appearance", {}).get("theme"):
                self.theme_changed.emit(self._data.appearance.theme)
            if old_data.get("appearance", {}).get("window_opacity") != new_data.get("appearance", {}).get(
                "window_opacity"
            ):
                self.opacity_changed.emit(self._data.appearance.window_opacity)
            if old_data.get("appearance", {}).get("glass_transparency") != new_data.get("appearance", {}).get(
                "glass_transparency"
            ):
                self.glass_transparency_changed.emit(self._data.appearance.glass_transparency)
            if old_data.get("features", {}).get("folders_on_top") != new_data.get("features", {}).get("folders_on_top"):
                self.folders_on_top_changed.emit(self._data.features.folders_on_top)
            if old_data.get("features", {}).get("show_path_bar") != new_data.get("features", {}).get("show_path_bar"):
                self.show_path_bar_changed.emit(self._data.features.show_path_bar)
            if old_data.get("features", {}).get("show_hidden_files") != new_data.get("features", {}).get(
                "show_hidden_files"
            ):
                self.show_hidden_changed.emit(self._data.features.show_hidden_files)
            if old_data.get("keyboard") != new_data.get("keyboard"):
                self.shortcuts_changed.emit()
            if (
                old_data.get("tabs") != new_data.get("tabs")
                or old_data.get("appearance", {}).get("show_tab_index")
                != new_data.get("appearance", {}).get("show_tab_index")
                or old_data.get("appearance", {}).get("expand_tabs")
                != new_data.get("appearance", {}).get("expand_tabs")
            ):
                self.tab_display_changed.emit()
            if old_data.get("context_menu_items") != new_data.get("context_menu_items"):
                self.context_menu_changed.emit()

        self.settings_changed.emit()

    def snapshot(self) -> dict:
        """Take a snapshot of current state for change detection."""
        return self._to_dict()

    def reset_defaults(self):
        """Reset all settings to defaults."""
        self._data = SettingsData()

    # --- Import / Export ---

    def export_to_file(self, filepath: str):
        data = self._to_dict()
        with open(filepath, "w") as f:
            json.dump(data, f, indent=2)

    def import_from_file(self, filepath: str):
        with open(filepath, "r") as f:
            raw = json.load(f)
        self._data = SettingsData()
        try:
            self._apply_dict(raw)
        except (TypeError, AttributeError, KeyError) as e:
            # Reset to defaults if the imported data has an invalid schema
            self._data = SettingsData()
            raise ValueError(f"Invalid settings format: {e}") from e

    # --- Autostart ---

    def update_autostart(self):
        """Create or remove ~/.config/autostart/ultrafinder.desktop based on start_at_login."""
        autostart_dir = os.path.expanduser("~/.config/autostart")
        desktop_file = os.path.join(autostart_dir, "ultrafinder.desktop")

        if self._data.other.start_at_login:
            os.makedirs(autostart_dir, exist_ok=True)
            content = (
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=UltraFinder\n"
                "Exec=ultrafinder\n"
                "Hidden=false\n"
                "NoDisplay=false\n"
                "X-GNOME-Autostart-enabled=true\n"
            )
            with open(desktop_file, "w") as f:
                f.write(content)
        else:
            if os.path.exists(desktop_file):
                os.remove(desktop_file)
