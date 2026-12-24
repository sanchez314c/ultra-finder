"""File panel — container with tab bar, toolbar, view stack, and path bar."""

import os
import subprocess

from PyQt6.QtCore import QEvent, QPointF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QDrag, QIcon, QKeyEvent, QPainter, QPen, QPixmap, QKeySequence
from PyQt6.QtCore import QMimeData
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QStackedWidget,
    QStyle,
    QStyleOption,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from core.clipboard import FileClipboard
from core.settings import Settings
from widgets.context_menu import build_context_menu
from widgets.icon_view import IconView
from widgets.list_view import ListView
from widgets.miller_view import MillerView
from widgets.path_bar import PathBar
from widgets.toolbar import PanelToolbar


def _make_close_icon(color: str = "#5c5c6a", size: int = 12) -> QIcon:
    """Generate an X close icon as a QIcon."""
    px = QPixmap(size, size)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(1.6)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    m = 3  # margin from edge
    p.drawLine(QPointF(m, m), QPointF(size - m, size - m))
    p.drawLine(QPointF(size - m, m), QPointF(m, size - m))
    p.end()
    return QIcon(px)


class TabData:
    """Data associated with a single tab."""

    def __init__(self, path: str, view_mode: str = "miller"):
        self.path = path
        self.view_mode = view_mode
        self.history: list[str] = [path]
        self.history_index: int = 0


TAB_DRAG_MIME = "application/x-ultrafinder-tab"


class JoinableTabBar(QTabBar):
    """Tab bar that can hand tabs to the other pane: context-menu actions
    plus drag a tab outside the bar onto the other pane's tab bar."""

    move_to_other_pane = pyqtSignal(int)
    tab_drop_received = pyqtSignal(str, int)  # (source pane role, source index)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pane_role = "left"
        self._press_index = -1
        self._press_pos = QPointF()
        self.setAcceptDrops(True)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            # PyQt6 is strict: QTabBar.tabAt takes QPoint, event.position() is QPointF.
            self._press_index = self.tabAt(event.position().toPoint())
            self._press_pos = event.position()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        if not (event.buttons() & Qt.MouseButton.LeftButton) or self._press_index < 0:
            return
        if (event.position() - self._press_pos).manhattanLength() < QApplication.startDragDistance():
            return
        if self.rect().contains(event.position().toPoint()):
            return  # inside the bar: QTabBar's own reorder drag takes over
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(TAB_DRAG_MIME, f"{self.pane_role}|{self._press_index}".encode())
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)
        self._press_index = -1

    def dragEnterEvent(self, e):
        if e.source() is not self and e.mimeData().hasFormat(TAB_DRAG_MIME):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        if e.source() is not self and e.mimeData().hasFormat(TAB_DRAG_MIME):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dropEvent(self, e):
        data = bytes(e.mimeData().data(TAB_DRAG_MIME)).decode()
        src_role, _, src_index = data.rpartition("|")
        self.tab_drop_received.emit(src_role, int(src_index))
        e.acceptProposedAction()


class FilePanel(QWidget):
    """Complete file panel with tabs, toolbar, view, and path bar."""

    selection_changed = pyqtSignal()
    directory_changed = pyqtSignal()
    preview_requested = pyqtSignal(str)  # spacebar Quick Look (list/icon modes)
    new_window_requested = pyqtSignal()
    dual_pane_requested = pyqtSignal(bool)
    move_tab_requested = pyqtSignal(int)  # move tab `index` to the other pane
    tab_drop_received = pyqtSignal(str, int)  # (source pane role, source index)
    path_error = pyqtSignal(str)  # typed path does not exist

    def __init__(self, initial_path: str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("filePanel")
        self.setAutoFillBackground(True)
        self._initial_path = initial_path or os.path.expanduser("~")
        self._tabs_data: list[TabData] = []
        self._closed_tabs: list[TabData] = []  # For reopen closed tab
        self._current_view_mode = "miller"
        self._show_hidden = False
        # Delayed auto-select (go-back/go-up) — parent-owned timer so it is
        # destroyed with the panel and cannot fire into deleted child views.
        self._auto_select_timer: QTimer | None = None
        self._pending_select_name = ""

        self._setup_ui()
        self.add_tab(self._initial_path)

        # Ctrl+L: focus the typed-path field (Finder/GNOME Files convention)
        go_action = QAction(self)
        go_action.setShortcut(QKeySequence("Ctrl+L"))
        go_action.triggered.connect(self.toolbar.focus_path_field)
        self.addAction(go_action)

    @property
    def pane_role(self) -> str:
        return self.tab_bar.pane_role

    @pane_role.setter
    def pane_role(self, role: str):
        self.tab_bar.pane_role = role

    def _show_tab_menu(self, pos):
        index = self.tab_bar.tabAt(pos)
        if index < 0:
            return
        self.tab_bar.setCurrentIndex(index)
        menu = QMenu(self)
        move = menu.addAction("Move to Other Pane")
        move.setToolTip("Moves this tab into the other pane and turns on split view")
        move.triggered.connect(lambda: self.move_tab_requested.emit(index))
        menu.addSeparator()
        reopen = menu.addAction("Reopen Closed Tab")
        reopen.setEnabled(bool(self._closed_tabs))
        reopen.triggered.connect(self.reopen_closed_tab)
        close = menu.addAction("Close Tab")
        close.setEnabled(self.tab_bar.count() > 1)
        close.triggered.connect(lambda: self._close_tab(self.tab_bar.tabAt(pos)))
        menu.exec(self.tab_bar.mapToGlobal(pos))

    def take_tab(self, index: int) -> TabData | None:
        """Remove the tab at *index* and return its state (moves between panes).

        Returns None when the panel has only this tab left — a pane always
        keeps at least one tab.
        """
        if self.tab_bar.count() <= 1 or not (0 <= index < len(self._tabs_data)):
            return None
        tab = self._tabs_data.pop(index)
        self.tab_bar.removeTab(index)
        return tab

    def receive_tab(self, tab: TabData):
        """Adopt a tab from the other pane and make it current."""
        self._tabs_data.append(tab)
        index = self.tab_bar.addTab(os.path.basename(tab.path) or tab.path)
        self._install_close_button(index)
        self.tab_bar.setCurrentIndex(index)

    def paintEvent(self, event):
        """Paint QSS background — required for plain QWidget with WA_TranslucentBackground."""
        opt = QStyleOption()
        opt.initFrom(self)
        p = QPainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)
        super().paintEvent(event)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Tab bar — close buttons are custom QPushButtons per tab; the bar
        # supports tab context menu + drag between panes (JoinableTabBar)
        self.tab_bar = JoinableTabBar()
        self.tab_bar.setObjectName("panelTabBar")
        self.tab_bar.setTabsClosable(False)  # We add our own close buttons
        self.tab_bar.setMovable(True)
        self.tab_bar.setExpanding(False)
        self.tab_bar.setDrawBase(False)
        self.tab_bar.currentChanged.connect(self._on_tab_changed)
        self.tab_bar.move_to_other_pane.connect(self.move_tab_requested.emit)
        self.tab_bar.tab_drop_received.connect(self.tab_drop_received.emit)
        self.tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tab_bar.customContextMenuRequested.connect(self._show_tab_menu)
        layout.addWidget(self.tab_bar)

        # Toolbar
        self.toolbar = PanelToolbar()
        self.toolbar.back_clicked.connect(self._go_back)
        self.toolbar.forward_clicked.connect(self._go_forward)
        self.toolbar.up_clicked.connect(self._go_up)
        self.toolbar.view_mode_changed.connect(self.set_view_mode)
        self.toolbar.hidden_toggled.connect(lambda _: self.toggle_hidden_files())
        self.toolbar.new_window_clicked.connect(self.new_window_requested.emit)
        self.toolbar.dual_pane_toggled.connect(self.dual_pane_requested.emit)
        # Wire toolbar search field to the quick filter
        self.toolbar.search_text_changed.connect(self._apply_name_filter)
        self.toolbar.search_clicked.connect(self._show_filter_bar)
        # Wire typed-path entry to navigation (Ctrl+L focuses it)
        self.toolbar.path_submitted.connect(self.navigate_to)
        self.toolbar.path_error.connect(self.path_error.emit)
        layout.addWidget(self.toolbar)

        # Quick Filter bar (hidden by default, toggle with Ctrl+F)
        self._filter_bar = QWidget()
        self._filter_bar.setObjectName("quickFilterBar")
        fb_layout = QHBoxLayout(self._filter_bar)
        fb_layout.setContentsMargins(6, 2, 6, 2)
        fb_layout.setSpacing(4)
        fb_layout.addWidget(QLabel("Filter:"))
        self._filter_input = QLineEdit()
        self._filter_input.setObjectName("quickFilterInput")
        self._filter_input.setPlaceholderText("Type to filter... (supports * ? wildcards)")
        self._filter_input.setClearButtonEnabled(True)
        self._filter_input.textChanged.connect(self._on_filter_changed)
        # Escape key closes filter bar
        self._filter_input.installEventFilter(self)
        fb_layout.addWidget(self._filter_input, stretch=1)
        self._filter_count = QLabel("")
        self._filter_count.setObjectName("filterCount")
        fb_layout.addWidget(self._filter_count)
        fb_close = QPushButton("×")
        fb_close.setFixedSize(20, 20)
        fb_close.setFlat(True)
        fb_close.clicked.connect(self._hide_filter_bar)
        fb_layout.addWidget(fb_close)
        self._filter_bar.setVisible(False)
        layout.addWidget(self._filter_bar)

        # View stack
        self.view_stack = QStackedWidget()
        self.view_stack.setObjectName("viewStack")
        self.view_stack.setAutoFillBackground(True)

        self.miller = MillerView(self._initial_path)
        self.miller.directory_changed.connect(self._on_directory_changed)
        self.miller.selection_changed.connect(self.selection_changed.emit)
        self.miller.file_open_requested.connect(self._open_file)
        self.miller.context_menu_requested.connect(self._show_context_menu)
        self.miller.middle_click_open.connect(self._middle_click_new_tab)

        self.list = ListView(self._initial_path)
        self.list.directory_changed.connect(self._on_directory_changed)
        self.list.selection_changed.connect(self.selection_changed.emit)
        self.list.file_open_requested.connect(self._open_file)
        self.list.preview_requested.connect(self.preview_requested.emit)
        self.list.context_menu_requested.connect(self._show_context_menu)
        self.list.middle_click_open.connect(self._middle_click_new_tab)

        self.icon = IconView(self._initial_path)
        self.icon.directory_changed.connect(self._on_directory_changed)
        self.icon.selection_changed.connect(self.selection_changed.emit)
        self.icon.file_open_requested.connect(self._open_file)
        self.icon.preview_requested.connect(self.preview_requested.emit)
        self.icon.context_menu_requested.connect(self._show_context_menu)
        self.icon.middle_click_open.connect(self._middle_click_new_tab)

        self.view_stack.addWidget(self.miller)  # index 0
        self.view_stack.addWidget(self.list)  # index 1
        self.view_stack.addWidget(self.icon)  # index 2

        layout.addWidget(self.view_stack, stretch=1)

        # Path bar
        self.path_bar = PathBar()
        self.path_bar.path_clicked.connect(self.navigate_to)
        layout.addWidget(self.path_bar)

    def eventFilter(self, obj, event):
        """Catch Escape in filter input to close filter bar."""
        if obj is self._filter_input and event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape:
                self._hide_filter_bar()
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event: QKeyEvent):
        """Handle panel-level keyboard shortcuts (gated by settings)."""
        clipboard = FileClipboard.instance()
        settings = Settings.instance()

        if event.key() == Qt.Key.Key_Backspace and settings.keyboard.backspace_goes_back:
            self._go_back()
            return
        elif event.key() == Qt.Key.Key_Delete:
            if settings.keyboard.delete_moves_to_trash:
                paths = self._get_selected_paths()
                if paths:
                    from widgets.context_menu import _move_to_trash

                    for p in paths:
                        _move_to_trash(p, self)
                    self.refresh_view()
                return
        elif event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            if event.key() == Qt.Key.Key_X and settings.features.cut_and_paste_enabled:
                paths = self._get_selected_paths()
                if paths:
                    clipboard.cut(paths)
                return
            elif event.key() == Qt.Key.Key_C:
                paths = self._get_selected_paths()
                if paths:
                    clipboard.copy(paths)
                return
            elif event.key() == Qt.Key.Key_V and settings.features.cut_and_paste_enabled:
                clipboard.paste(self.current_path())
                return
            elif event.key() == Qt.Key.Key_H:
                self.toggle_hidden_files()
                return
            elif event.key() == Qt.Key.Key_F:
                self._show_filter_bar()
                return
        super().keyPressEvent(event)

    def _get_selected_paths(self) -> list[str]:
        """Get selected file paths from the active view."""
        if self._current_view_mode == "miller":
            return self.miller.get_selected_paths()
        elif self._current_view_mode == "list":
            return self.list.get_selected_paths()
        elif self._current_view_mode == "icon":
            return self.icon.get_selected_paths()
        return []

    def _middle_click_new_tab(self, path: str):
        """Open a folder in a new tab via middle-click."""
        if os.path.isdir(path):
            self.add_tab(path)

    def _open_file(self, path: str):
        """Open a file with the default application."""
        subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _show_context_menu(self, path: str, global_pos):
        """Show context menu at the given position."""
        menu = build_context_menu(path, self.current_path(), parent=self)
        menu.exec(global_pos)

    def toggle_hidden_files(self):
        """Toggle show/hide hidden files."""
        self._show_hidden = not self._show_hidden
        self.miller.set_show_hidden(self._show_hidden)
        self.list.set_show_hidden(self._show_hidden)
        self.icon.set_show_hidden(self._show_hidden)

    # ── Quick Filter bar ──
    def _show_filter_bar(self):
        """Show the quick filter bar and focus the input."""
        self._filter_bar.setVisible(True)
        self._filter_input.setFocus()
        self._filter_input.selectAll()

    def _hide_filter_bar(self):
        """Hide the filter bar and clear the filter."""
        self._filter_bar.setVisible(False)
        self._filter_input.clear()
        self._apply_name_filter("")

    def _on_filter_changed(self, text: str):
        """Apply the filter pattern to all views."""
        self._apply_name_filter(text)

    def _apply_name_filter(self, pattern: str):
        """Push name filter to all proxy models."""
        self.miller.set_name_filter(pattern)
        self.list.set_name_filter(pattern)
        self.icon.set_name_filter(pattern)
        if pattern:
            self._filter_count.setText(f"({self._count_visible_items()} visible)")
        else:
            self._filter_count.setText("")

    def _count_visible_items(self) -> int:
        """Count visible items in the current view's proxy model."""
        if self._current_view_mode == "miller":
            return self.miller.get_item_count()
        elif self._current_view_mode == "list":
            return self.list.get_item_count()
        elif self._current_view_mode == "icon":
            return self.icon.get_item_count()
        return 0

    def refresh_view(self):
        """Force refresh the current view."""
        if self._current_view_mode == "miller":
            self.miller.refresh()
        elif self._current_view_mode == "list":
            self.list.refresh()
        elif self._current_view_mode == "icon":
            self.icon.refresh()

    def add_tab(self, path: str | None = None):
        """Add a new tab."""
        path = path or os.path.expanduser("~")
        tab_data = TabData(path, self._current_view_mode)
        self._tabs_data.append(tab_data)

        label = os.path.basename(path) or path
        index = self.tab_bar.addTab(label)
        self._install_close_button(index)
        self.tab_bar.setCurrentIndex(index)

    def _install_close_button(self, index: int):
        """Install a custom close QPushButton on the given tab."""
        btn = QPushButton()
        btn.setObjectName("tabCloseBtn")
        btn.setFixedSize(16, 16)
        btn.setIcon(_make_close_icon("#5c5c6a"))
        btn.setFlat(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip("Close Tab")
        btn.clicked.connect(lambda _checked, b=btn: self._close_tab_by_button(b))
        self.tab_bar.setTabButton(index, QTabBar.ButtonPosition.RightSide, btn)

    def _close_tab_by_button(self, btn):
        """Find which tab owns this close button and close it."""
        for i in range(self.tab_bar.count()):
            if self.tab_bar.tabButton(i, QTabBar.ButtonPosition.RightSide) is btn:
                self._close_tab(i)
                return

    def update_tab_labels(self, show_index: bool = False):
        """Refresh tab labels to include/exclude index numbers."""
        for i, tab in enumerate(self._tabs_data):
            label = os.path.basename(tab.path) or tab.path
            if show_index:
                label = f"{i + 1}: {label}"
            self.tab_bar.setTabText(i, label)

    def _close_tab(self, index: int):
        """Close a tab. Keep at least one open. Save for reopen."""
        if self.tab_bar.count() <= 1:
            return
        # Save to closed tabs stack
        if 0 <= index < len(self._tabs_data):
            self._closed_tabs.append(self._tabs_data[index])
            # Keep max 10 closed tabs
            if len(self._closed_tabs) > 10:
                self._closed_tabs.pop(0)
        self._tabs_data.pop(index)
        self.tab_bar.removeTab(index)

    def close_current_tab(self):
        """Close the currently active tab."""
        self._close_tab(self.tab_bar.currentIndex())

    def reopen_closed_tab(self):
        """Reopen the most recently closed tab."""
        if self._closed_tabs:
            tab = self._closed_tabs.pop()
            self.add_tab(tab.path)

    def _on_tab_changed(self, index: int):
        """Switch to the selected tab's state."""
        if index < 0 or index >= len(self._tabs_data):
            return

        tab = self._tabs_data[index]
        self._current_view_mode = tab.view_mode
        self._navigate_view(tab.path)
        self._update_toolbar_state(tab)

    def _on_directory_changed(self, path: str):
        """Called when a view navigates to a new directory."""
        index = self.tab_bar.currentIndex()
        if index < 0 or index >= len(self._tabs_data):
            return

        tab = self._tabs_data[index]

        # Update history
        if tab.history_index < len(tab.history) - 1:
            tab.history = tab.history[: tab.history_index + 1]
        tab.history.append(path)
        tab.history_index = len(tab.history) - 1
        tab.path = path

        # Update tab label
        label = os.path.basename(path) or path
        self.tab_bar.setTabText(index, label)

        # Update path bar
        self.path_bar.set_path(path)

        # Update toolbar nav state
        self._update_toolbar_state(tab)

        self.directory_changed.emit()

    def _update_toolbar_state(self, tab: TabData):
        self.toolbar.set_nav_enabled(
            back=tab.history_index > 0, forward=tab.history_index < len(tab.history) - 1, up=tab.path != "/"
        )
        self.toolbar.set_active_view(tab.view_mode)

    def navigate_to(self, path: str):
        """Navigate the current view to the given path."""
        if not os.path.isdir(path):
            return
        self._navigate_view(path)
        self._on_directory_changed(path)

    def _navigate_view(self, path: str):
        """Direct the active view widget to navigate."""
        if self._current_view_mode == "miller":
            self.view_stack.setCurrentIndex(0)
            self.miller.navigate_to(path)
        elif self._current_view_mode == "list":
            self.view_stack.setCurrentIndex(1)
            self.list.navigate_to(path)
        elif self._current_view_mode == "icon":
            self.view_stack.setCurrentIndex(2)
            self.icon.navigate_to(path)

        self.path_bar.set_path(path)

    def set_view_mode(self, mode: str):
        """Switch between miller, list, and icon views."""
        self._current_view_mode = mode
        index = self.tab_bar.currentIndex()
        if 0 <= index < len(self._tabs_data):
            self._tabs_data[index].view_mode = mode

        path = self.current_path()
        self._navigate_view(path)
        self.toolbar.set_active_view(mode)

    def _go_back(self):
        index = self.tab_bar.currentIndex()
        if index < 0:
            return
        tab = self._tabs_data[index]
        if tab.history_index > 0:
            # Remember the folder we came from for auto-select
            came_from = tab.path
            tab.history_index -= 1
            path = tab.history[tab.history_index]
            tab.path = path
            self._navigate_view(path)
            self.tab_bar.setTabText(index, os.path.basename(path) or path)
            self.path_bar.set_path(path)
            self._update_toolbar_state(tab)
            self.directory_changed.emit()
            # Auto-select the folder we navigated from
            if came_from and os.path.dirname(came_from) == path:
                self._auto_select_item(os.path.basename(came_from))

    def _go_forward(self):
        index = self.tab_bar.currentIndex()
        if index < 0:
            return
        tab = self._tabs_data[index]
        if tab.history_index < len(tab.history) - 1:
            tab.history_index += 1
            path = tab.history[tab.history_index]
            tab.path = path
            self._navigate_view(path)
            self.tab_bar.setTabText(index, os.path.basename(path) or path)
            self.path_bar.set_path(path)
            self._update_toolbar_state(tab)
            self.directory_changed.emit()

    def _go_up(self):
        path = self.current_path()
        parent = os.path.dirname(path)
        if parent and parent != path:
            folder_name = os.path.basename(path)
            self.navigate_to(parent)
            self._auto_select_item(folder_name)

    def current_path(self) -> str:
        index = self.tab_bar.currentIndex()
        if 0 <= index < len(self._tabs_data):
            return self._tabs_data[index].path
        return self._initial_path

    def _auto_select_item(self, name: str):
        """Auto-select an item by name in the current view (used on go-back/go-up)."""
        # Parent-owned single-shot instead of QTimer.singleShot(): the timer
        # dies with the panel, so it can never fire into deleted views if
        # the panel closes within the 200ms window.
        self._pending_select_name = name
        if self._auto_select_timer is None:
            self._auto_select_timer = QTimer(self)
            self._auto_select_timer.setSingleShot(True)
            self._auto_select_timer.timeout.connect(self._do_auto_select)
        self._auto_select_timer.start(200)

    def _do_auto_select(self):
        name = self._pending_select_name
        if self._current_view_mode == "list":
            self._select_by_name_in_tree(self.list, name)
        elif self._current_view_mode == "icon":
            self._select_by_name_in_list(self.icon, name)
        # Miller handles this differently — the column chain rebuilds

    def _select_by_name_in_tree(self, view, name: str):
        """Select an item by display name in a QTreeView."""
        model = view.model()
        root = view.rootIndex()
        for row in range(model.rowCount(root)):
            idx = model.index(row, 0, root)
            if idx.data(Qt.ItemDataRole.DisplayRole) == name:
                view.setCurrentIndex(idx)
                view.scrollTo(idx)
                break

    def _select_by_name_in_list(self, view, name: str):
        """Select an item by display name in a QListView."""
        model = view.model()
        root = view.rootIndex()
        for row in range(model.rowCount(root)):
            idx = model.index(row, 0, root)
            if idx.data(Qt.ItemDataRole.DisplayRole) == name:
                view.setCurrentIndex(idx)
                view.scrollTo(idx)
                break

    def get_selection_info(self) -> dict:
        """Get info about current selection for the status bar."""
        path = self.current_path()
        info = {"path": path, "total": 0, "selected": 0, "size": 0}

        if self._current_view_mode == "miller":
            info["total"] = self.miller.get_item_count()
            selected = self.miller.get_selected_path()
            if selected:
                info["selected"] = 1
                try:
                    if os.path.isfile(selected):
                        info["size"] = os.path.getsize(selected)
                except OSError:
                    pass
        elif self._current_view_mode == "list":
            info["total"] = self.list.get_item_count()
            paths = self.list.get_selected_paths()
            info["selected"] = len(paths)
            info["size"] = self.list.get_selected_size()
        elif self._current_view_mode == "icon":
            info["total"] = self.icon.get_item_count()
            paths = self.icon.get_selected_paths()
            info["selected"] = len(paths)
            info["size"] = self.icon.get_selected_size()

        return info
