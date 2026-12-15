"""Settings dialog — 6-tab preferences panel inspired by XtraFinder."""

import json
import os

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.settings import DEFAULT_SHORTCUTS, Settings
from widgets.shortcut_edit import ShortcutEdit


class SettingsDialog(QDialog):
    """Tabbed preferences dialog."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.setFixedSize(720, 560)
        self.setObjectName("settingsDialog")

        self._settings = Settings.instance()
        self._snapshot = self._settings.snapshot()

        self._setup_ui()
        self._load_current()

    def _setup_ui(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # --- Category sidebar ---
        self._category_list = QListWidget()
        self._category_list.setObjectName("settingsCategoryList")
        self._category_list.setFixedWidth(160)
        self._category_list.setIconSize(QSize(20, 20))

        categories = [
            ("Features", "preferences-system"),
            ("Appearance", "preferences-desktop-theme"),
            ("Keyboard", "preferences-desktop-keyboard"),
            ("Tabs", "tab-new"),
            ("Dual Panel", "view-split-left-right"),
            ("Other", "preferences-other"),
        ]
        for name, icon_name in categories:
            item = QListWidgetItem(QIcon.fromTheme(icon_name), name)
            item.setSizeHint(QSize(160, 36))
            self._category_list.addItem(item)

        self._category_list.currentRowChanged.connect(self._on_category_changed)
        outer.addWidget(self._category_list)

        # --- Right side: pages + buttons ---
        right = QVBoxLayout()
        right.setContentsMargins(8, 8, 8, 8)
        right.setSpacing(8)

        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_features_page())
        self._pages.addWidget(self._build_appearance_page())
        self._pages.addWidget(self._build_keyboard_page())
        self._pages.addWidget(self._build_tabs_page())
        self._pages.addWidget(self._build_dual_panel_page())
        self._pages.addWidget(self._build_other_page())
        right.addWidget(self._pages, stretch=1)

        # --- Button box ---
        self._button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Apply
            | QDialogButtonBox.StandardButton.RestoreDefaults
        )
        self._button_box.accepted.connect(self._on_ok)
        self._button_box.rejected.connect(self.reject)
        self._button_box.clicked.connect(self._on_button_clicked)
        right.addWidget(self._button_box)

        outer.addLayout(right, stretch=1)

        self._category_list.setCurrentRow(0)

    def _on_category_changed(self, row: int):
        self._pages.setCurrentIndex(row)

    # ===========================
    #  PAGE BUILDERS
    # ===========================

    def _build_features_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        # File Operations
        grp1 = QGroupBox("File Operations")
        g1 = QVBoxLayout(grp1)
        self._chk_cut_paste = QCheckBox("Enable Cut && Paste (Ctrl+X/V)")
        g1.addWidget(self._chk_cut_paste)
        self._chk_copy_queue = QCheckBox("Enable Copy/Paste Queue (sequential FIFO)")
        g1.addWidget(self._chk_copy_queue)
        layout.addWidget(grp1)

        # Navigation
        grp2 = QGroupBox("Navigation")
        g2 = QVBoxLayout(grp2)
        self._chk_folders_on_top = QCheckBox("Keep folders on top when sorting")
        g2.addWidget(self._chk_folders_on_top)
        self._chk_auto_refresh_back = QCheckBox("Auto-refresh after navigating back")
        g2.addWidget(self._chk_auto_refresh_back)
        self._chk_auto_open_hover = QCheckBox("Auto-open folder when dragging over it")
        g2.addWidget(self._chk_auto_open_hover)
        layout.addWidget(grp2)

        # Display
        grp3 = QGroupBox("Display")
        g3 = QVBoxLayout(grp3)
        self._chk_auto_col_width = QCheckBox("Auto-adjust Miller column widths")
        g3.addWidget(self._chk_auto_col_width)
        self._chk_path_bar_ctx = QCheckBox("Enable right-click on path bar")
        g3.addWidget(self._chk_path_bar_ctx)
        self._chk_show_path_bar = QCheckBox("Show path bar")
        g3.addWidget(self._chk_show_path_bar)
        self._chk_show_hidden = QCheckBox("Show hidden files by default")
        g3.addWidget(self._chk_show_hidden)
        layout.addWidget(grp3)

        layout.addStretch()
        return page

    def _build_appearance_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        # Theme
        grp1 = QGroupBox("Theme")
        g1 = QFormLayout(grp1)
        self._combo_theme = QComboBox()
        try:
            from core.themes import get_theme_display_names

            for theme_id, display_name in get_theme_display_names():
                self._combo_theme.addItem(display_name, theme_id)
        except ImportError:
            self._combo_theme.addItems(["neo-noir-glass", "dark", "light"])
        g1.addRow("Theme:", self._combo_theme)

        opacity_row = QHBoxLayout()
        self._slider_opacity = QSlider(Qt.Orientation.Horizontal)
        self._slider_opacity.setRange(50, 100)
        self._slider_opacity.setTickInterval(10)
        self._slider_opacity.setTickPosition(QSlider.TickPosition.TicksBelow)
        self._slider_opacity.valueChanged.connect(self._on_opacity_slider)
        opacity_row.addWidget(self._slider_opacity)
        self._lbl_opacity = QLabel("100%")
        self._lbl_opacity.setFixedWidth(40)
        opacity_row.addWidget(self._lbl_opacity)
        g1.addRow("Window Opacity:", opacity_row)

        glass_row = QHBoxLayout()
        self._slider_glass = QSlider(Qt.Orientation.Horizontal)
        self._slider_glass.setRange(0, 100)
        self._slider_glass.setTickInterval(10)
        self._slider_glass.setTickPosition(QSlider.TickPosition.TicksBelow)
        self._slider_glass.valueChanged.connect(self._on_glass_slider)
        glass_row.addWidget(self._slider_glass)
        self._lbl_glass = QLabel("0%")
        self._lbl_glass.setFixedWidth(40)
        glass_row.addWidget(self._lbl_glass)
        g1.addRow("Glass Transparency:", glass_row)
        layout.addWidget(grp1)

        # Sidebar
        grp2 = QGroupBox("Sidebar")
        g2 = QVBoxLayout(grp2)
        self._chk_colored_icons = QCheckBox("Show colored sidebar icons")
        g2.addWidget(self._chk_colored_icons)
        self._chk_label_colors = QCheckBox("Show tag label colors")
        g2.addWidget(self._chk_label_colors)
        layout.addWidget(grp2)

        # Views
        grp3 = QGroupBox("Views")
        g3 = QFormLayout(grp3)
        self._combo_default_view = QComboBox()
        self._combo_default_view.addItems(["miller", "list", "icon"])
        g3.addRow("Default view mode:", self._combo_default_view)
        self._chk_miller_icons = QCheckBox("Show file icons in Miller columns")
        g3.addRow(self._chk_miller_icons)
        layout.addWidget(grp3)

        # Tabs Appearance
        grp4 = QGroupBox("Tabs")
        g4 = QVBoxLayout(grp4)
        self._chk_tab_index_appear = QCheckBox('Show tab index number ("1: folder")')
        g4.addWidget(self._chk_tab_index_appear)
        self._chk_expand_tabs_appear = QCheckBox("Expand tabs to fill available space")
        g4.addWidget(self._chk_expand_tabs_appear)
        layout.addWidget(grp4)

        layout.addStretch()
        return page

    def _build_keyboard_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        # Key Behavior
        grp1 = QGroupBox("Key Behavior")
        g1 = QVBoxLayout(grp1)
        self._chk_enter_opens = QCheckBox("Enter/Return opens selected item")
        g1.addWidget(self._chk_enter_opens)
        self._chk_backspace_back = QCheckBox("Backspace navigates back")
        g1.addWidget(self._chk_backspace_back)
        self._chk_delete_trash = QCheckBox("Delete key moves to Trash")
        g1.addWidget(self._chk_delete_trash)
        self._chk_ctrl_num_tab = QCheckBox("Ctrl+1-9 switches tabs")
        g1.addWidget(self._chk_ctrl_num_tab)
        layout.addWidget(grp1)

        # Custom Shortcuts
        grp2 = QGroupBox("Custom Shortcuts")
        g2 = QVBoxLayout(grp2)

        # Use a scroll area for the shortcuts tree
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        self._shortcuts_layout = QVBoxLayout(scroll_widget)
        self._shortcuts_layout.setContentsMargins(4, 4, 4, 4)
        self._shortcuts_layout.setSpacing(2)

        self._shortcut_editors = {}
        # Will be populated in _load_current
        scroll.setWidget(scroll_widget)
        g2.addWidget(scroll)
        layout.addWidget(grp2, stretch=1)

        return page

    def _build_tabs_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        # Behavior
        grp1 = QGroupBox("Behavior")
        g1 = QVBoxLayout(grp1)
        self._chk_tab_index_tabs = QCheckBox("Show tab index number")
        g1.addWidget(self._chk_tab_index_tabs)
        self._chk_expand_tabs_tabs = QCheckBox("Expand tabs to fill tab bar")
        g1.addWidget(self._chk_expand_tabs_tabs)
        self._chk_save_tabs_quit = QCheckBox("Save and restore tabs on quit/launch")
        g1.addWidget(self._chk_save_tabs_quit)
        layout.addWidget(grp1)

        # External Navigation
        grp2 = QGroupBox("External Navigation")
        g2 = QVBoxLayout(grp2)
        self._chk_ext_new_window = QCheckBox("Open external directories in new window")
        g2.addWidget(self._chk_ext_new_window)
        self._chk_mid_click_new_tab = QCheckBox("Middle-click on tab bar opens new tab")
        g2.addWidget(self._chk_mid_click_new_tab)
        layout.addWidget(grp2)

        layout.addStretch()
        return page

    def _build_dual_panel_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        # Panel
        grp1 = QGroupBox("Panel")
        g1 = QFormLayout(grp1)
        self._lbl_dp_toggle = QLabel()
        g1.addRow("Toggle shortcut:", self._lbl_dp_toggle)
        self._lbl_dp_move = QLabel()
        g1.addRow("Move to other panel:", self._lbl_dp_move)
        layout.addWidget(grp1)

        # Sidebar Integration
        grp2 = QGroupBox("Sidebar Integration")
        g2 = QVBoxLayout(grp2)
        self._chk_second_sidebar = QCheckBox("Show second sidebar in dual panel mode")
        g2.addWidget(self._chk_second_sidebar)
        self._chk_mid_click_sidebar = QCheckBox("Middle-click sidebar item opens in second panel")
        g2.addWidget(self._chk_mid_click_sidebar)
        self._chk_ctrl_click_sidebar = QCheckBox("Ctrl+click sidebar item opens in second panel")
        g2.addWidget(self._chk_ctrl_click_sidebar)
        layout.addWidget(grp2)

        layout.addStretch()
        return page

    def _build_other_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        # System
        grp1 = QGroupBox("System")
        g1 = QVBoxLayout(grp1)
        self._chk_start_login = QCheckBox("Start UltraFinder at login")
        g1.addWidget(self._chk_start_login)
        layout.addWidget(grp1)

        # Defaults
        grp2 = QGroupBox("Defaults")
        g2 = QFormLayout(grp2)
        self._combo_terminal = QComboBox()
        self._combo_terminal.addItems(
            ["auto", "gnome-terminal", "konsole", "xfce4-terminal", "alacritty", "kitty", "xterm"]
        )
        g2.addRow("Preferred terminal:", self._combo_terminal)
        self._combo_copy_format = QComboBox()
        self._combo_copy_format.addItems(["posix", "terminal", "filename"])
        g2.addRow("Copy path format:", self._combo_copy_format)
        layout.addWidget(grp2)

        # Confirmations
        grp_conf = QGroupBox("Confirmations")
        gc = QVBoxLayout(grp_conf)
        self._chk_confirm_delete = QCheckBox("Confirm before permanent delete")
        gc.addWidget(self._chk_confirm_delete)
        self._chk_confirm_trash = QCheckBox("Confirm before moving to trash")
        gc.addWidget(self._chk_confirm_trash)
        layout.addWidget(grp_conf)

        # Context Menu Items
        grp3 = QGroupBox("Context Menu Items")
        g3 = QVBoxLayout(grp3)

        ctx_scroll = QScrollArea()
        ctx_scroll.setWidgetResizable(True)
        ctx_widget = QWidget()
        self._ctx_layout = QVBoxLayout(ctx_widget)
        self._ctx_layout.setContentsMargins(4, 4, 4, 4)
        self._ctx_layout.setSpacing(2)
        self._ctx_checkboxes = {}
        ctx_scroll.setWidget(ctx_widget)
        g3.addWidget(ctx_scroll)
        layout.addWidget(grp3, stretch=1)

        # Import/Export
        grp4 = QGroupBox("Import / Export")
        g4 = QHBoxLayout(grp4)
        btn_export = QPushButton("Export Settings...")
        btn_export.clicked.connect(self._export_settings)
        g4.addWidget(btn_export)
        btn_import = QPushButton("Import Settings...")
        btn_import.clicked.connect(self._import_settings)
        g4.addWidget(btn_import)
        layout.addWidget(grp4)

        return page

    # ===========================
    #  LOAD / SAVE
    # ===========================

    def _load_current(self):
        s = self._settings

        # Features
        self._chk_cut_paste.setChecked(s.features.cut_and_paste_enabled)
        self._chk_copy_queue.setChecked(s.features.copy_paste_queue_enabled)
        self._chk_folders_on_top.setChecked(s.features.folders_on_top)
        self._chk_auto_refresh_back.setChecked(s.features.auto_refresh_on_go_back)
        self._chk_auto_col_width.setChecked(s.features.auto_adjust_column_width)
        self._chk_auto_open_hover.setChecked(s.features.auto_open_folder_on_hover)
        self._chk_path_bar_ctx.setChecked(s.features.path_bar_context_menu)
        self._chk_show_path_bar.setChecked(s.features.show_path_bar)
        self._chk_show_hidden.setChecked(s.features.show_hidden_files)

        # Appearance
        idx = self._combo_theme.findData(s.appearance.theme)
        if idx >= 0:
            self._combo_theme.setCurrentIndex(idx)
        else:
            self._combo_theme.setCurrentText(s.appearance.theme)
        self._slider_opacity.setValue(int(s.appearance.window_opacity * 100))
        self._lbl_opacity.setText(f"{int(s.appearance.window_opacity * 100)}%")
        self._slider_glass.setValue(int(s.appearance.glass_transparency * 100))
        self._lbl_glass.setText(f"{int(s.appearance.glass_transparency * 100)}%")
        self._chk_colored_icons.setChecked(s.appearance.show_colored_sidebar_icons)
        self._chk_label_colors.setChecked(s.appearance.show_label_colors)
        self._combo_default_view.setCurrentText(s.appearance.default_view_mode)
        self._chk_miller_icons.setChecked(s.appearance.show_icons_in_miller)
        self._chk_tab_index_appear.setChecked(s.appearance.show_tab_index)
        self._chk_expand_tabs_appear.setChecked(s.appearance.expand_tabs)

        # Keyboard
        self._chk_enter_opens.setChecked(s.keyboard.enter_opens_selection)
        self._chk_backspace_back.setChecked(s.keyboard.backspace_goes_back)
        self._chk_delete_trash.setChecked(s.keyboard.delete_moves_to_trash)
        self._chk_ctrl_num_tab.setChecked(s.keyboard.ctrl_number_switches_tab)
        self._populate_shortcuts(s.keyboard.custom_shortcuts)

        # Tabs
        self._chk_tab_index_tabs.setChecked(s.tabs.show_tab_index)
        self._chk_expand_tabs_tabs.setChecked(s.tabs.expand_tabs_to_fill)
        self._chk_save_tabs_quit.setChecked(s.tabs.save_tabs_on_quit)
        self._chk_ext_new_window.setChecked(s.tabs.external_open_in_new_window)
        self._chk_mid_click_new_tab.setChecked(s.tabs.middle_click_tab_bar_new_tab)

        # Dual Panel
        self._lbl_dp_toggle.setText(s.dual_panel.toggle_shortcut)
        self._lbl_dp_move.setText(s.dual_panel.move_to_other_panel_shortcut)
        self._chk_second_sidebar.setChecked(s.dual_panel.show_second_sidebar)
        self._chk_mid_click_sidebar.setChecked(s.dual_panel.middle_click_sidebar_opens_second)
        self._chk_ctrl_click_sidebar.setChecked(s.dual_panel.ctrl_click_sidebar_opens_second)

        # Other
        self._chk_start_login.setChecked(s.other.start_at_login)
        self._combo_terminal.setCurrentText(s.other.preferred_terminal)
        self._combo_copy_format.setCurrentText(s.other.copy_path_default_format)
        self._chk_confirm_delete.setChecked(s.other.confirm_delete)
        self._chk_confirm_trash.setChecked(s.other.confirm_trash)
        self._populate_context_menu(s.context_menu)

    def _populate_shortcuts(self, shortcuts: dict):
        # Clear existing
        while self._shortcuts_layout.count():
            item = self._shortcuts_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._shortcut_editors.clear()

        # Working copy for conflict detection
        self._working_shortcuts = dict(shortcuts)

        labels = {
            "new_tab": "New Tab",
            "close_tab": "Close Tab",
            "reopen_tab": "Reopen Closed Tab",
            "new_window": "New Window",
            "quit": "Quit",
            "cut": "Cut",
            "copy": "Copy",
            "paste": "Paste",
            "select_all": "Select All",
            "miller_view": "Miller Columns",
            "list_view": "List View",
            "icon_view": "Icon View",
            "toggle_hidden": "Toggle Hidden Files",
            "toggle_dual_pane": "Toggle Dual Pane",
            "refresh": "Refresh",
            "command_palette": "Command Palette",
            "go_back": "Go Back",
            "go_forward": "Go Forward",
            "go_up": "Go Up",
            "go_home": "Go Home",
            "rename": "Rename",
            "preferences": "Preferences",
        }

        for action, label_text in labels.items():
            current = shortcuts.get(action, DEFAULT_SHORTCUTS.get(action, ""))
            default = DEFAULT_SHORTCUTS.get(action, "")

            row = QHBoxLayout()
            lbl = QLabel(label_text)
            lbl.setFixedWidth(150)
            row.addWidget(lbl)

            editor = ShortcutEdit(action, current, default, self._working_shortcuts)
            self._shortcut_editors[action] = editor
            row.addWidget(editor)
            row.addStretch()

            container = QWidget()
            container.setLayout(row)
            self._shortcuts_layout.addWidget(container)

    def _populate_context_menu(self, items: dict):
        while self._ctx_layout.count():
            item = self._ctx_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._ctx_checkboxes.clear()

        labels = {
            "open": "Open",
            "open_with": "Open With...",
            "open_in_new_tab": "Open in New Tab",
            "open_in_new_window": "Open in New Window",
            "cut": "Cut",
            "copy": "Copy",
            "paste": "Paste",
            "copy_path": "Copy Path",
            "move_to": "Move to...",
            "copy_to": "Copy to...",
            "new_file": "New File",
            "new_folder": "New Folder",
            "rename": "Rename",
            "make_symlink": "Make Symbolic Link",
            "move_to_trash": "Move to Trash",
            "delete_permanently": "Delete Permanently",
            "new_terminal_here": "New Terminal Here",
            "launch_as_admin": "Launch as Administrator",
            "properties": "Properties",
            "refresh": "Refresh",
        }

        for key, label_text in labels.items():
            chk = QCheckBox(label_text)
            visible = items.get(key, {}).get("visible", True)
            chk.setChecked(visible)
            self._ctx_checkboxes[key] = chk
            self._ctx_layout.addWidget(chk)

    def _save_to_settings(self):
        s = self._settings

        # Features
        s.features.cut_and_paste_enabled = self._chk_cut_paste.isChecked()
        s.features.copy_paste_queue_enabled = self._chk_copy_queue.isChecked()
        s.features.folders_on_top = self._chk_folders_on_top.isChecked()
        s.features.auto_refresh_on_go_back = self._chk_auto_refresh_back.isChecked()
        s.features.auto_adjust_column_width = self._chk_auto_col_width.isChecked()
        s.features.auto_open_folder_on_hover = self._chk_auto_open_hover.isChecked()
        s.features.path_bar_context_menu = self._chk_path_bar_ctx.isChecked()
        s.features.show_path_bar = self._chk_show_path_bar.isChecked()
        s.features.show_hidden_files = self._chk_show_hidden.isChecked()

        # Appearance
        s.appearance.theme = self._combo_theme.currentData() or self._combo_theme.currentText()
        s.appearance.window_opacity = self._slider_opacity.value() / 100.0
        s.appearance.glass_transparency = self._slider_glass.value() / 100.0
        s.appearance.show_colored_sidebar_icons = self._chk_colored_icons.isChecked()
        s.appearance.show_label_colors = self._chk_label_colors.isChecked()
        s.appearance.default_view_mode = self._combo_default_view.currentText()
        s.appearance.show_icons_in_miller = self._chk_miller_icons.isChecked()
        s.appearance.show_tab_index = self._chk_tab_index_appear.isChecked()
        s.appearance.expand_tabs = self._chk_expand_tabs_appear.isChecked()

        # Keyboard
        s.keyboard.enter_opens_selection = self._chk_enter_opens.isChecked()
        s.keyboard.backspace_goes_back = self._chk_backspace_back.isChecked()
        s.keyboard.delete_moves_to_trash = self._chk_delete_trash.isChecked()
        s.keyboard.ctrl_number_switches_tab = self._chk_ctrl_num_tab.isChecked()
        s.keyboard.custom_shortcuts = dict(self._working_shortcuts)

        # Tabs
        s.tabs.show_tab_index = self._chk_tab_index_tabs.isChecked()
        s.tabs.expand_tabs_to_fill = self._chk_expand_tabs_tabs.isChecked()
        s.tabs.save_tabs_on_quit = self._chk_save_tabs_quit.isChecked()
        s.tabs.external_open_in_new_window = self._chk_ext_new_window.isChecked()
        s.tabs.middle_click_tab_bar_new_tab = self._chk_mid_click_new_tab.isChecked()

        # Dual Panel
        s.dual_panel.show_second_sidebar = self._chk_second_sidebar.isChecked()
        s.dual_panel.middle_click_sidebar_opens_second = self._chk_mid_click_sidebar.isChecked()
        s.dual_panel.ctrl_click_sidebar_opens_second = self._chk_ctrl_click_sidebar.isChecked()

        # Other
        s.other.start_at_login = self._chk_start_login.isChecked()
        s.other.preferred_terminal = self._combo_terminal.currentText()
        s.other.copy_path_default_format = self._combo_copy_format.currentText()
        s.other.confirm_delete = self._chk_confirm_delete.isChecked()
        s.other.confirm_trash = self._chk_confirm_trash.isChecked()

        # Autostart
        s.update_autostart()

        # Context menu items
        for key, chk in self._ctx_checkboxes.items():
            if key in s.context_menu:
                s.context_menu[key]["visible"] = chk.isChecked()

    # ===========================
    #  BUTTON HANDLERS
    # ===========================

    def _on_ok(self):
        self._save_to_settings()
        self._settings.apply(self._snapshot)
        self.accept()

    def _on_button_clicked(self, button: QAbstractButton):
        role = self._button_box.buttonRole(button)
        if role == QDialogButtonBox.ButtonRole.ApplyRole:
            self._save_to_settings()
            self._settings.apply(self._snapshot)
            self._snapshot = self._settings.snapshot()
        elif role == QDialogButtonBox.ButtonRole.ResetRole:
            reply = QMessageBox.question(
                self,
                "Reset Defaults",
                "Reset all settings to defaults?\n\nThis cannot be undone.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._settings.reset_defaults()
                self._load_current()

    def _on_opacity_slider(self, value: int):
        self._lbl_opacity.setText(f"{value}%")
        # Live preview
        window = self.parent()
        if window:
            window.setWindowOpacity(value / 100.0)

    def _on_glass_slider(self, value: int):
        self._lbl_glass.setText(f"{value}%")
        # Live preview — update glass container transparency
        window = self.parent()
        if window and hasattr(window, "container"):
            window.container.set_glass_transparency(value / 100.0)

    # ===========================
    #  IMPORT / EXPORT
    # ===========================

    def _export_settings(self):
        from core.portal_dialogs import get_save_file_name

        filepath = get_save_file_name(
            self, "Export Settings", os.path.expanduser("~/ultrafinder-settings.json"), "JSON Files (*.json)"
        )
        if filepath:
            try:
                self._save_to_settings()
                self._settings.export_to_file(filepath)
                QMessageBox.information(self, "Export", f"Settings exported to:\n{filepath}")
            except OSError as e:
                QMessageBox.warning(self, "Error", f"Export failed: {e}")

    def _import_settings(self):
        from core.portal_dialogs import get_open_file_name

        filepath = get_open_file_name(self, "Import Settings", os.path.expanduser("~"), "JSON Files (*.json)")
        if filepath:
            try:
                self._settings.import_from_file(filepath)
                self._load_current()
                QMessageBox.information(self, "Import", "Settings imported. Click OK or Apply to activate.")
            except (json.JSONDecodeError, OSError, ValueError) as e:
                QMessageBox.warning(self, "Error", f"Import failed: {e}")
