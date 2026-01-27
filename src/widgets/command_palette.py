"""Command palette — fuzzy-search quick command launcher (Ctrl+Shift+P)."""

import os

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QIcon, QKeyEvent
from PyQt6.QtWidgets import QApplication, QDialog, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout


class CommandItem:
    """A single command entry."""

    def __init__(self, name: str, description: str, callback, icon_name: str = ""):
        self.name = name
        self.description = description
        self.callback = callback
        self.icon_name = icon_name


class CommandPalette(QDialog):
    """Fuzzy-search command palette overlay."""

    command_executed = pyqtSignal(str)

    def __init__(self, commands: list[CommandItem], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Quick Commands")
        self.setWindowFlags(Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setFixedWidth(500)
        self.setMaximumHeight(400)
        self.setObjectName("commandPalette")

        self._commands = commands
        self._filtered: list[CommandItem] = list(commands)

        self._setup_ui()
        self._populate()

        # Position at top-center of parent
        if parent:
            parent_rect = parent.geometry()
            x = parent_rect.x() + (parent_rect.width() - 500) // 2
            y = parent_rect.y() + 80
            self.move(x, y)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("commandSearch")
        self.search_input.setPlaceholderText("Type a command...")
        self.search_input.textChanged.connect(self._on_filter)
        self.search_input.setStyleSheet("")
        layout.addWidget(self.search_input)

        self.results_list = QListWidget()
        self.results_list.setObjectName("commandResults")
        self.results_list.setStyleSheet("")
        self.results_list.itemActivated.connect(self._on_activate)
        layout.addWidget(self.results_list)

        # Styling handled by QSS theme
        self.setStyleSheet("")

    def _populate(self):
        self.results_list.clear()
        for cmd in self._filtered:
            item = QListWidgetItem()
            item.setText(f"{cmd.name}  —  {cmd.description}")
            if cmd.icon_name:
                icon = QIcon.fromTheme(cmd.icon_name)
                if not icon.isNull():
                    item.setIcon(icon)
            item.setData(Qt.ItemDataRole.UserRole, cmd)
            self.results_list.addItem(item)
        if self.results_list.count() > 0:
            self.results_list.setCurrentRow(0)

    def _on_filter(self, text: str):
        query = text.lower().strip()
        if not query:
            self._filtered = list(self._commands)
        else:
            self._filtered = [
                cmd for cmd in self._commands if query in cmd.name.lower() or query in cmd.description.lower()
            ]
        self._populate()

    def _on_activate(self, item: QListWidgetItem):
        cmd = item.data(Qt.ItemDataRole.UserRole)
        if cmd and cmd.callback:
            self.accept()
            cmd.callback()
            self.command_executed.emit(cmd.name)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            current = self.results_list.currentItem()
            if current:
                self._on_activate(current)
        elif event.key() == Qt.Key.Key_Down:
            row = self.results_list.currentRow()
            if row < self.results_list.count() - 1:
                self.results_list.setCurrentRow(row + 1)
        elif event.key() == Qt.Key.Key_Up:
            row = self.results_list.currentRow()
            if row > 0:
                self.results_list.setCurrentRow(row - 1)
        else:
            # Forward to search input
            self.search_input.keyPressEvent(event)


def build_commands(app) -> list[CommandItem]:
    """Build the full command list from the app instance."""
    commands = []

    # Navigation
    commands.append(
        CommandItem(
            "Go Home",
            "Navigate to home directory",
            lambda: app._active_panel().navigate_to(os.path.expanduser("~")),
            "user-home",
        )
    )
    commands.append(
        CommandItem("Go Root", "Navigate to /", lambda: app._active_panel().navigate_to("/"), "drive-harddisk")
    )
    commands.append(
        CommandItem(
            "Go Desktop",
            "Navigate to Desktop",
            lambda: app._active_panel().navigate_to(os.path.expanduser("~/Desktop")),
            "user-desktop",
        )
    )
    commands.append(
        CommandItem(
            "Go Documents",
            "Navigate to Documents",
            lambda: app._active_panel().navigate_to(os.path.expanduser("~/Documents")),
            "folder-documents",
        )
    )
    commands.append(
        CommandItem(
            "Go Downloads",
            "Navigate to Downloads",
            lambda: app._active_panel().navigate_to(os.path.expanduser("~/Downloads")),
            "folder-download",
        )
    )
    commands.append(
        CommandItem(
            "Go Trash",
            "Navigate to Trash",
            lambda: app._active_panel().navigate_to(os.path.expanduser("~/.local/share/Trash/files")),
            "user-trash",
        )
    )

    # View modes
    commands.append(
        CommandItem(
            "Miller Columns",
            "Switch to Miller columns view (Ctrl+3)",
            lambda: app._active_panel().set_view_mode("miller"),
            "view-column-symbolic",
        )
    )
    commands.append(
        CommandItem(
            "List View",
            "Switch to list view (Ctrl+2)",
            lambda: app._active_panel().set_view_mode("list"),
            "view-list-symbolic",
        )
    )
    commands.append(
        CommandItem(
            "Icon View",
            "Switch to icon view (Ctrl+1)",
            lambda: app._active_panel().set_view_mode("icon"),
            "view-grid-symbolic",
        )
    )

    # Tabs
    commands.append(CommandItem("New Tab", "Open a new tab (Ctrl+T)", lambda: app._active_panel().add_tab(), "tab-new"))
    commands.append(
        CommandItem("Close Tab", "Close current tab (Ctrl+W)", lambda: app._active_panel().close_current_tab())
    )
    commands.append(
        CommandItem(
            "Reopen Closed Tab",
            "Reopen last closed tab (Ctrl+Shift+T)",
            lambda: app._active_panel().reopen_closed_tab(),
        )
    )

    # Toggle features
    commands.append(
        CommandItem(
            "Toggle Hidden Files",
            "Show/hide hidden files (Ctrl+H)",
            lambda: app._toggle_hidden(not app._show_hidden),
            "view-hidden",
        )
    )
    commands.append(
        CommandItem(
            "Toggle Dual Pane",
            "Enable/disable dual pane (Ctrl+Shift+D)",
            lambda: app._toggle_dual_pane(not app._dual_pane),
        )
    )

    # File operations
    commands.append(CommandItem("New File", "Create a new empty file", lambda: _quick_new_file(app), "document-new"))
    commands.append(CommandItem("New Folder", "Create a new folder", lambda: _quick_new_folder(app), "folder-new"))
    commands.append(
        CommandItem(
            "New Terminal Here",
            "Open terminal at current directory",
            lambda: _quick_terminal(app),
            "utilities-terminal",
        )
    )
    commands.append(
        CommandItem("Refresh", "Refresh current view (F5)", lambda: app._active_panel().refresh_view(), "view-refresh")
    )

    # Clipboard
    commands.append(
        CommandItem(
            "Copy Path",
            "Copy current path to clipboard",
            lambda: QApplication.clipboard().setText(app._active_panel().current_path()),
            "edit-copy",
        )
    )

    # Window
    commands.append(CommandItem("New Window", "Open a new UltraFinder window (Ctrl+N)", lambda: app._new_window()))
    commands.append(CommandItem("About UltraFinder", "Show version information", lambda: app._show_about()))

    # Workspace
    commands.append(
        CommandItem("Save Workspace", "Save current tabs as a named workspace", lambda: _save_workspace(app))
    )
    commands.append(CommandItem("Load Workspace", "Restore a saved workspace", lambda: _load_workspace(app)))

    # Preferences
    commands.append(
        CommandItem(
            "Preferences", "Open settings dialog (Ctrl+,)", lambda: app._show_preferences(), "preferences-system"
        )
    )

    return commands


def _quick_new_file(app):
    from PyQt6.QtWidgets import QInputDialog

    name, ok = QInputDialog.getText(app, "New File", "Filename:")
    if ok and name.strip():
        path = os.path.join(app._active_panel().current_path(), name.strip())
        try:
            open(path, "w").close()
            app._active_panel().refresh_view()
        except OSError:
            pass


def _quick_new_folder(app):
    from PyQt6.QtWidgets import QInputDialog

    name, ok = QInputDialog.getText(app, "New Folder", "Folder name:")
    if ok and name.strip():
        path = os.path.join(app._active_panel().current_path(), name.strip())
        try:
            os.makedirs(path, exist_ok=True)
            app._active_panel().refresh_view()
        except OSError:
            pass


def _quick_terminal(app):
    import shlex
    import subprocess

    directory = app._active_panel().current_path()
    terminals = [
        ["gnome-terminal", "--working-directory", directory],
        ["xfce4-terminal", "--working-directory", directory],
        ["konsole", "--workdir", directory],
        ["xterm", "-e", f"cd {shlex.quote(directory)} && bash"],
    ]
    for cmd in terminals:
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except FileNotFoundError:
            continue


def _save_workspace(app):
    from PyQt6.QtWidgets import QInputDialog

    name, ok = QInputDialog.getText(app, "Save Workspace", "Workspace name:")
    if ok and name.strip():
        from core.workspace import WorkspaceManager

        WorkspaceManager.instance().save(name.strip(), app)


def _load_workspace(app):
    from PyQt6.QtWidgets import QInputDialog

    from core.workspace import WorkspaceManager

    mgr = WorkspaceManager.instance()
    names = mgr.list_workspaces()
    if not names:
        from PyQt6.QtWidgets import QMessageBox

        QMessageBox.information(app, "Workspaces", "No saved workspaces found.")
        return
    name, ok = QInputDialog.getItem(app, "Load Workspace", "Select workspace:", names, 0, False)
    if ok and name:
        mgr.load(name, app)
