"""Detail list view with columns — Name, Size, Type, Date Modified."""

import os
import stat

from PyQt6.QtCore import QDir, QModelIndex, Qt, pyqtSignal
from PyQt6.QtGui import QFileSystemModel, QKeyEvent, QMouseEvent
from PyQt6.QtWidgets import QAbstractItemView, QFrame, QHeaderView, QTreeView

from core.dir_size import format_size, get_dir_size_manager
from widgets.folders_first_proxy import FoldersFirstProxy
from widgets.ghost_delegate import GhostDelegate


class SizeAwareFileSystemModel(QFileSystemModel):
    """QFileSystemModel that shows real recursive folder sizes in the Size column.

    While a folder walk is pending the Size cell shows "..."; when the shared
    DirSizeManager finishes it emits size_ready and the cell updates via
    dataChanged (which also re-sorts). `size()` returns real numeric sizes for
    files AND folders so sorting by Size is meaningful for both.
    Symlinks always report the size of the link itself, never the target.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sizes = get_dir_size_manager()
        self._sizes.size_ready.connect(self._on_size_ready)

    def size(self, index: QModelIndex) -> int:  # numeric sort source (FoldersFirstProxy.lessThan)
        if not index.isValid():
            return 0
        path = self.filePath(index)
        try:
            st = os.lstat(path)
        except OSError:
            return 0
        if not stat.S_ISDIR(st.st_mode):
            return int(st.st_size)
        value = self._sizes.request_size(path)  # triggers the async walk
        return value if value is not None else 0

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):  # noqa: D102
        if index.isValid() and role == Qt.ItemDataRole.DisplayRole and index.column() == 1:
            path = self.filePath(index)
            try:
                is_dir = stat.S_ISDIR(os.lstat(path).st_mode)
            except OSError:
                return ""
            if is_dir:
                size = self._sizes.request_size(path)
                return format_size(size) if size is not None else "..."
            try:
                return format_size(os.path.getsize(path))
            except OSError:
                return ""
        return super().data(index, role)

    def _on_size_ready(self, path: str, _size: int):
        """A folder walk finished: refresh its Size cell (dynamic sort re-runs)."""
        index = self.index(path)
        if index.isValid():
            same = index.siblingAtColumn(1)
            self.dataChanged.emit(same, same)


class ListView(QTreeView):
    """Detailed list view with sortable columns."""

    directory_changed = pyqtSignal(str)
    selection_changed = pyqtSignal()
    file_open_requested = pyqtSignal(str)
    preview_requested = pyqtSignal(str)  # spacebar Quick Look
    context_menu_requested = pyqtSignal(str, object)  # path, QPoint
    middle_click_open = pyqtSignal(str)  # path for new tab

    def __init__(self, initial_path: str = None, parent=None):
        super().__init__(parent)
        self.setObjectName("listView")
        self.setAutoFillBackground(True)
        self._current_path = initial_path or os.path.expanduser("~")

        self.setRootIsDecorated(False)
        self.setItemsExpandable(False)
        self.setAlternatingRowColors(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSortingEnabled(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)

        # Ghost delegate for cut-file opacity
        self._ghost_delegate = GhostDelegate(self)
        self.setItemDelegate(self._ghost_delegate)

        # Drag & drop
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

        # Model (real folder sizes in the Size column, numeric size sorting)
        self._fs_model = SizeAwareFileSystemModel()
        self._fs_model.setRootPath(self._current_path)
        self._fs_model.setFilter(QDir.Filter.AllEntries | QDir.Filter.NoDotAndDotDot | QDir.Filter.AllDirs)
        self._fs_model.setReadOnly(False)

        # Proxy for folders-first sorting
        self._proxy = FoldersFirstProxy()
        self._proxy.setSourceModel(self._fs_model)

        self.setModel(self._proxy)
        self._fs_model.directoryLoaded.connect(self._on_directory_loaded)
        self._set_root(self._current_path)

        # Column setup: Name, Size, Type, Date Modified
        header = self.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)

        # Default sort: folders first, name ascending
        self._proxy.sort(0, Qt.SortOrder.AscendingOrder)

        # Signals
        self.doubleClicked.connect(self._on_double_clicked)
        self.selectionModel().selectionChanged.connect(lambda: self.selection_changed.emit())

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
        """Enter opens selection, Space previews, F2 renames."""
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            for path in self.get_selected_paths():
                if os.path.isdir(path):
                    self.navigate_to(path)
                    return
                elif os.path.isfile(path):
                    self.file_open_requested.emit(path)
                    return
            return
        elif event.key() == Qt.Key.Key_Space:
            paths = self.get_selected_paths()
            if paths:
                self.preview_requested.emit(paths[0])
            return
        elif event.key() == Qt.Key.Key_F2:
            indexes = self.selectedIndexes()
            if indexes:
                self.edit(indexes[0])
            return
        super().keyPressEvent(event)

    def _on_context_menu(self, pos):
        index = self.indexAt(pos)
        if index.isValid():
            source_idx = self._proxy.mapToSource(index)
            path = self._fs_model.filePath(source_idx)
        else:
            path = self._current_path
        global_pos = self.viewport().mapToGlobal(pos)
        self.context_menu_requested.emit(path, global_pos)

    def _set_root(self, path: str):
        root_index = self._fs_model.index(path)
        proxy_root = self._proxy.mapFromSource(root_index)
        if proxy_root.isValid():  # never clobber a good root with an unresolvable one
            self.setRootIndex(proxy_root)

    def _on_directory_loaded(self, path: str):
        """The model resolves directories asynchronously; once our root path is
        loaded its proxy mapping can be resolved, so re-anchor the root index."""
        if path == self._current_path:
            self._set_root(self._current_path)

    def navigate_to(self, path: str):
        if not os.path.isdir(path):
            return
        self._current_path = path
        self._fs_model.setRootPath(path)
        self._set_root(path)
        self.directory_changed.emit(path)

    def _on_double_clicked(self, proxy_index: QModelIndex):
        source_index = self._proxy.mapToSource(proxy_index)
        path = self._fs_model.filePath(source_index)
        if os.path.isdir(path):
            self.navigate_to(path)
        elif os.path.isfile(path):
            self.file_open_requested.emit(path)

    def current_path(self) -> str:
        return self._current_path

    def get_selected_paths(self) -> list[str]:
        paths = []
        for proxy_idx in self.selectedIndexes():
            if proxy_idx.column() == 0:
                source_idx = self._proxy.mapToSource(proxy_idx)
                paths.append(self._fs_model.filePath(source_idx))
        return paths

    def get_item_count(self) -> int:
        return self._proxy.rowCount(self.rootIndex())

    def get_selected_size(self) -> int:
        """Byte total of the selection; folder sizes come from the size cache."""
        total = 0
        manager = get_dir_size_manager()
        for path in self.get_selected_paths():
            try:
                st = os.lstat(path)
            except OSError:
                continue
            if stat.S_ISDIR(st.st_mode):
                size = manager.request_size(path)
                if size is not None:
                    total += size
            else:
                total += int(st.st_size)
        return total

    def set_show_hidden(self, show: bool):
        self._proxy.set_show_hidden(show)

    def set_name_filter(self, pattern: str):
        """Set quick name filter pattern."""
        self._proxy.set_name_filter(pattern)

    def set_folders_on_top(self, enabled: bool):
        self._proxy.set_folders_on_top(enabled)

    def refresh(self):
        path = self._current_path
        self._fs_model.setRootPath("")
        self._fs_model.setRootPath(path)
        self._set_root(path)
