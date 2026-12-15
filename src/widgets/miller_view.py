"""Miller columns view — the signature cascading folder navigation with auto-width."""

import os

from PyQt6 import sip
from PyQt6.QtCore import QDir, QModelIndex, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QFontMetrics, QKeyEvent, QMouseEvent, QPainter
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStyle,
    QStyleOption,
    QStyleOptionViewItem,
    QTreeView,
    QWidget,
)

from core.dir_size import DirSizeToolTipModel, format_size, get_dir_size_manager
from core.file_tags import get_tag
from widgets.folders_first_proxy import FoldersFirstProxy
from widgets.ghost_delegate import GhostDelegate
from widgets.preview_panel import PreviewPanel


def _guarded_single_shot(msec: int, widget: QWidget, callback, *args):
    """QTimer.singleShot that safely no-ops if the widget's C++ object has been
    deleted by the time the timer fires (pending timers on deleteLater'd views
    must never touch dead C++ objects)."""

    def run():
        try:
            if sip.isdeleted(widget):
                return
        except RuntimeError:
            return
        try:
            callback(*args)
        except RuntimeError:
            return  # C++ object died between the check and the call

    QTimer.singleShot(msec, run)


class MillerSizeDelegate(GhostDelegate):
    """GhostDelegate that draws the real file/folder size right-aligned.

    Files show their size immediately; folders show "..." until the shared
    DirSizeManager finishes the walk and emits size_ready. The name is painted
    into a trimmed rect so it never collides with the size text.
    """

    SIZE_AREA_WIDTH = 58  # reserved right-hand zone for the size text
    MIN_WIDTH_FOR_SIZE = 170  # narrower rows skip the size text (tooltip has it)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sizes = get_dir_size_manager()

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex):
        path = self._resolve_path(index)
        if not path or option.rect.width() < self.MIN_WIDTH_FOR_SIZE:
            super().paint(painter, option, index)
            return

        # Name + ghost + tag dot inside the trimmed rect (size zone excluded)
        trimmed = QStyleOptionViewItem(option)
        trimmed.rect = option.rect.adjusted(0, 0, -(self.SIZE_AREA_WIDTH + 6), 0)
        super().paint(painter, trimmed, index)

        size = self._sizes.request_size(path)  # triggers the async walk for folders
        size_text = format_size(size) if size is not None else "..."

        if path not in self._tag_cache:
            self._tag_cache[path] = get_tag(path)
        right_pad = 4 + 12 if self._tag_cache[path] else 4  # keep clear of tag dots

        painter.save()
        font = QFont(option.font)
        font.setPointSizeF(max(7.0, option.font.pointSizeF() - 1.0))
        painter.setFont(font)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        color = option.palette.color(
            option.palette.ColorRole.HighlightedText if selected else option.palette.ColorRole.Text
        )
        color.setAlpha(170)
        painter.setPen(color)
        text_rect = option.rect.adjusted(0, 0, -right_pad, 0)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, size_text)
        painter.restore()


class MillerColumn(QTreeView):
    """Single column in the Miller columns view with auto-width sizing."""

    # Auto-width sizing constants
    MIN_COLUMN_WIDTH = 140
    MAX_COLUMN_WIDTH = 380
    ICON_WIDTH = 24  # icon + padding
    DIR_ARROW_WIDTH = 16  # directory disclosure arrow
    ITEM_PADDING = 28  # left + right padding
    SIZE_RESERVE_WIDTH = 64  # right-aligned real-size text (MillerSizeDelegate zone + gap)
    MAX_ROWS_TO_SCAN = 500  # cap row scanning for performance

    item_activated = pyqtSignal(str, int)  # path, column_index
    file_open_requested = pyqtSignal(str)  # file path to open
    selection_changed = pyqtSignal()
    preview_requested = pyqtSignal(str)  # spacebar Quick Look
    context_menu_requested = pyqtSignal(str, object)  # path, QPoint
    middle_click_open = pyqtSignal(str)  # path to open in new tab

    def __init__(self, path: str, column_index: int, parent=None):
        super().__init__(parent)
        self.column_index = column_index
        self._path = path

        self.setObjectName("millerColumn")
        self.setAutoFillBackground(True)
        self.setRootIsDecorated(False)
        self.setItemsExpandable(False)
        self.setHeaderHidden(True)
        self.setAlternatingRowColors(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        self.setMinimumWidth(100)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)

        # Ghost delegate for cut-file opacity + real sizes right-aligned
        self._ghost_delegate = MillerSizeDelegate(self)
        self.setItemDelegate(self._ghost_delegate)

        # Drag & drop
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

        # Model (tooltips carry the real file/folder size)
        self._fs_model = DirSizeToolTipModel()
        self._fs_model.setRootPath(path)
        self._fs_model.setFilter(QDir.Filter.AllEntries | QDir.Filter.NoDotAndDotDot | QDir.Filter.AllDirs)
        self._fs_model.setReadOnly(False)

        # Proxy for folders-first sorting
        self._proxy = FoldersFirstProxy()
        self._proxy.setSourceModel(self._fs_model)

        self.setModel(self._proxy)
        root_index = self._fs_model.index(path)
        proxy_root = self._proxy.mapFromSource(root_index)
        self.setRootIndex(proxy_root)

        # Hide all columns except Name
        self.setColumnHidden(1, True)  # Size
        self.setColumnHidden(2, True)  # Type
        self.setColumnHidden(3, True)  # Date Modified

        # Sort by name, folders first
        self._proxy.sort(0, Qt.SortOrder.AscendingOrder)

        # Connect signals
        self.clicked.connect(self._on_clicked)
        self.doubleClicked.connect(self._on_double_clicked)

        # Auto-width: wait for model to populate then size.
        # Use a parented QTimer so it is automatically cancelled if this
        # column is destroyed before the 150 ms fires — prevents the segfault
        # that occurs when deleteLater() queues destruction but a singleShot
        # still holds a bare reference to the (now-dead) C++ object.
        self._fs_model.directoryLoaded.connect(self._auto_resize_width)
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.timeout.connect(self._auto_resize_width)
        self._resize_timer.start(150)

        # Repaint rows when any folder size finishes ("..." -> real size)
        get_dir_size_manager().size_ready.connect(self._on_size_ready)

    def _on_size_ready(self, _path: str, _size: int):
        self.viewport().update()

    def _auto_resize_width(self, path: str = ""):
        """Auto-adjust column width to fit the longest filename. THE critical feature.
        Sets initial preferred width; user can drag splitter handles to override."""
        fm = QFontMetrics(self.font())
        max_width = self.MIN_COLUMN_WIDTH

        root = self.rootIndex()
        if not root.isValid():
            # Cold start: the model resolved this directory asynchronously after
            # construction, so the root index set in __init__ was unresolvable.
            # Re-anchor now that mappings can be built, then size against it.
            src = self._fs_model.index(path or self._path)
            if src.isValid():
                proxy_root = self._proxy.mapFromSource(src)
                if proxy_root.isValid():
                    self.setRootIndex(proxy_root)
                    root = proxy_root
        if not root.isValid():
            return  # still unresolved; the next directoryLoaded retries
        row_count = self.model().rowCount(root)

        for row in range(min(row_count, self.MAX_ROWS_TO_SCAN)):
            index = self.model().index(row, 0, root)
            name = index.data(Qt.ItemDataRole.DisplayRole)
            if name:
                text_width = fm.horizontalAdvance(str(name))
                source_idx = self._proxy.mapToSource(index)
                is_dir = self._fs_model.isDir(source_idx)
                row_width = (
                    self.ICON_WIDTH
                    + text_width
                    + self.ITEM_PADDING
                    + self.SIZE_RESERVE_WIDTH
                    + (self.DIR_ARROW_WIDTH if is_dir else 0)
                )
                max_width = max(max_width, row_width)

        self._preferred_width = min(max(max_width, self.MIN_COLUMN_WIDTH), self.MAX_COLUMN_WIDTH)
        self.resize(self._preferred_width, self.height())

    def sizeHint(self) -> QSize:
        """Return the auto-calculated preferred width."""
        w = getattr(self, "_preferred_width", 200)
        return QSize(w, super().sizeHint().height())

    def mousePressEvent(self, event: QMouseEvent):
        """Middle-click opens folder in a new tab."""
        if event.button() == Qt.MouseButton.MiddleButton:
            index = self.indexAt(event.pos())
            if index.isValid():
                source_idx = self._proxy.mapToSource(index)
                path = self._fs_model.filePath(source_idx)
                if os.path.isdir(path):
                    self.middle_click_open.emit(path)
                    return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent):
        """Enter opens selection, Space toggles preview, F2 renames."""
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            indexes = self.selectedIndexes()
            if indexes:
                source_idx = self._proxy.mapToSource(indexes[0])
                path = self._fs_model.filePath(source_idx)
                if os.path.isdir(path):
                    self.item_activated.emit(path, self.column_index)
                elif os.path.isfile(path):
                    self.file_open_requested.emit(path)
            return
        elif event.key() == Qt.Key.Key_Space:
            indexes = self.selectedIndexes()
            if indexes:
                source_idx = self._proxy.mapToSource(indexes[0])
                path = self._fs_model.filePath(source_idx)
                self.preview_requested.emit(path)
            return
        elif event.key() == Qt.Key.Key_F2:
            # Rename mode
            indexes = self.selectedIndexes()
            if indexes:
                self.edit(indexes[0])
            return
        elif event.key() == Qt.Key.Key_Backspace:
            # Handled by parent
            pass
        super().keyPressEvent(event)

    def _on_clicked(self, proxy_index: QModelIndex):
        source_index = self._proxy.mapToSource(proxy_index)
        path = self._fs_model.filePath(source_index)
        if os.path.isdir(path):
            self.item_activated.emit(path, self.column_index)
        self.selection_changed.emit()

    def _on_double_clicked(self, proxy_index: QModelIndex):
        source_index = self._proxy.mapToSource(proxy_index)
        path = self._fs_model.filePath(source_index)
        if os.path.isfile(path):
            self.file_open_requested.emit(path)

    def _on_context_menu(self, pos):
        index = self.indexAt(pos)
        if index.isValid():
            source_idx = self._proxy.mapToSource(index)
            path = self._fs_model.filePath(source_idx)
        else:
            path = self._path
        global_pos = self.viewport().mapToGlobal(pos)
        self.context_menu_requested.emit(path, global_pos)

    def get_selected_path(self) -> str:
        indexes = self.selectedIndexes()
        if indexes:
            source_index = self._proxy.mapToSource(indexes[0])
            return self._fs_model.filePath(source_index)
        return ""

    def get_path(self) -> str:
        return self._path

    def set_show_hidden(self, show: bool):
        """Toggle hidden file visibility."""
        self._proxy.set_show_hidden(show)

    def set_name_filter(self, pattern: str):
        """Set quick name filter pattern."""
        self._proxy.set_name_filter(pattern)

    def set_folders_on_top(self, enabled: bool):
        self._proxy.set_folders_on_top(enabled)


class MillerView(QWidget):
    """Miller columns container — cascading folder navigation."""

    directory_changed = pyqtSignal(str)
    selection_changed = pyqtSignal()
    file_open_requested = pyqtSignal(str)
    context_menu_requested = pyqtSignal(str, object)  # path, QPoint
    middle_click_open = pyqtSignal(str)  # path for new tab

    def __init__(self, initial_path: str = None, parent=None):
        super().__init__(parent)
        self.setObjectName("millerView")
        self.setAutoFillBackground(True)
        self._columns: list[MillerColumn] = []
        self._current_path = initial_path or os.path.expanduser("~")
        self._show_hidden = False
        self._name_filter = ""

        self._setup_ui()
        self._add_column(self._current_path, activate=False)

    def paintEvent(self, event):
        """Paint QSS background — required for plain QWidget with WA_TranslucentBackground."""
        opt = QStyleOption()
        opt.initFrom(self)
        p = QPainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)

    def _setup_ui(self):
        # Scroll area for horizontal scrolling of columns
        self._scroll = QScrollArea()
        self._scroll.setObjectName("millerScroll")
        self._scroll.setWidgetResizable(False)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)

        # Splitter for resizable columns
        self._splitter = QSplitter(Qt.Orientation.Horizontal)
        self._splitter.setObjectName("millerSplitter")
        self._splitter.setHandleWidth(2)
        self._splitter.setChildrenCollapsible(False)

        self._scroll.setWidget(self._splitter)

        # Preview panel (Quick Look style)
        self._preview = PreviewPanel()
        self._preview.setObjectName("millerPreview")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._scroll, stretch=1)
        layout.addWidget(self._preview)

    def _update_container_size(self):
        """Resize splitter to fit all columns."""
        total_width = sum(col.sizeHint().width() for col in self._columns)
        vp = self._scroll.viewport()
        self._splitter.setFixedWidth(max(total_width + 20, vp.width()))
        self._splitter.setFixedHeight(vp.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_container_size()

    def _add_column(self, path: str, activate: bool = True):
        """Add a new column for the given directory path."""
        col_index = len(self._columns)
        column = MillerColumn(path, col_index)
        column.item_activated.connect(self._on_column_activated)
        column.file_open_requested.connect(self.file_open_requested.emit)
        column.selection_changed.connect(self._update_preview)
        column.selection_changed.connect(self.selection_changed.emit)
        column.preview_requested.connect(self._toggle_preview)
        column.context_menu_requested.connect(self.context_menu_requested.emit)
        column.middle_click_open.connect(self.middle_click_open.emit)
        column.set_show_hidden(self._show_hidden)
        if self._name_filter:
            column.set_name_filter(self._name_filter)

        self._splitter.addWidget(column)
        self._columns.append(column)

        if activate:
            # Scroll to the new column after it sizes itself
            _guarded_single_shot(200, self, self._scroll_to_end)

        _guarded_single_shot(200, self, self._update_container_size)

    def _scroll_to_end(self):
        self._update_container_size()
        sb = self._scroll.horizontalScrollBar()
        sb.setValue(sb.maximum())

    def _on_column_activated(self, path: str, column_index: int):
        """Handle a directory being selected in a column."""
        if not os.path.isdir(path):
            return

        # Remove columns to the right of the activated column.
        # Disconnect all signals BEFORE setParent(None)/deleteLater so that
        # any pending QTimer callbacks or model signals cannot fire on the
        # dead C++ object and segfault the process.
        while len(self._columns) > column_index + 1:
            col = self._columns.pop()
            try:
                col.item_activated.disconnect()
                col.file_open_requested.disconnect()
                col.selection_changed.disconnect()
                col.preview_requested.disconnect()
                col.context_menu_requested.disconnect()
                col.middle_click_open.disconnect()
                col._fs_model.directoryLoaded.disconnect(col._auto_resize_width)
            except RuntimeError:
                pass  # already disconnected / C++ object already gone
            col.setParent(None)
            col.deleteLater()

        # Add new column for the selected directory
        self._current_path = path
        self._add_column(path)
        self.directory_changed.emit(path)

    def navigate_to(self, path: str):
        """Navigate to an absolute path, rebuilding columns."""
        if not os.path.isdir(path):
            return

        # Clear all columns — disconnect signals first to prevent ghost callbacks
        # from pending QTimer / model signals on deleteLater'd objects.
        while self._columns:
            col = self._columns.pop()
            try:
                col.item_activated.disconnect()
                col.file_open_requested.disconnect()
                col.selection_changed.disconnect()
                col.preview_requested.disconnect()
                col.context_menu_requested.disconnect()
                col.middle_click_open.disconnect()
                col._fs_model.directoryLoaded.disconnect(col._auto_resize_width)
            except RuntimeError:
                pass
            col.setParent(None)
            col.deleteLater()

        # Build column chain from root to target
        self._current_path = path

        # Determine the chain of directories
        parts = []
        current = path
        while True:
            parts.append(current)
            parent = os.path.dirname(current)
            if parent == current:
                break
            current = parent
        parts.reverse()

        # Add columns for each directory in the chain
        for p in parts:
            self._add_column(p, activate=False)

        # Scroll to end
        _guarded_single_shot(300, self, self._scroll_to_end)
        self.directory_changed.emit(path)

    def current_path(self) -> str:
        return self._current_path

    def get_selected_path(self) -> str:
        """Return the selected file/folder path in the rightmost active column."""
        for col in reversed(self._columns):
            selected = col.get_selected_path()
            if selected:
                return selected
        return self._current_path

    def get_selected_paths(self) -> list[str]:
        """Return list of selected paths (for clipboard operations)."""
        selected = self.get_selected_path()
        return [selected] if selected and selected != self._current_path else []

    def get_item_count(self) -> int:
        """Count items in the current (rightmost) directory."""
        if self._columns:
            last_col = self._columns[-1]
            return last_col.model().rowCount(last_col.rootIndex())
        return 0

    def _toggle_preview(self, path: str):
        """Spacebar Quick Look — toggle preview panel visibility."""
        if self._preview.isVisible():
            self._preview.clear()
        else:
            self._preview.preview_path(path)

    def _update_preview(self):
        """Update the preview panel with the currently selected file/folder."""
        selected = self.get_selected_path()
        if selected and selected != self._current_path:
            self._preview.preview_path(selected)
        else:
            self._preview.clear()

    def set_show_hidden(self, show: bool):
        """Toggle hidden files in all columns."""
        self._show_hidden = show
        for col in self._columns:
            col.set_show_hidden(show)

    def set_name_filter(self, pattern: str):
        """Set quick name filter pattern in all columns."""
        self._name_filter = pattern
        for col in self._columns:
            col.set_name_filter(pattern)

    def set_folders_on_top(self, enabled: bool):
        """Toggle folders-first sorting in all columns."""
        for col in self._columns:
            col.set_folders_on_top(enabled)

    def refresh(self):
        """Force refresh all columns."""
        path = self._current_path
        self.navigate_to(path)
