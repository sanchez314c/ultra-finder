"""Icon/grid view for file browsing."""

import os

from PyQt6.QtCore import QDir, QModelIndex, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFileSystemModel, QKeyEvent, QMouseEvent
from PyQt6.QtWidgets import QAbstractItemView, QFrame, QListView

from widgets.folders_first_proxy import FoldersFirstProxy
from widgets.thumbnail_delegate import ThumbnailDelegate


class IconView(QListView):
    """Grid icon view for files and folders."""

    directory_changed = pyqtSignal(str)
    selection_changed = pyqtSignal()
    file_open_requested = pyqtSignal(str)
    preview_requested = pyqtSignal(str)  # spacebar Quick Look
    context_menu_requested = pyqtSignal(str, object)  # path, QPoint
    middle_click_open = pyqtSignal(str)  # path for new tab

    def __init__(self, initial_path: str = None, parent=None):
        super().__init__(parent)
        self.setObjectName("iconView")
        self.setAutoFillBackground(True)
        self._current_path = initial_path or os.path.expanduser("~")

        self.setViewMode(QListView.ViewMode.IconMode)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setIconSize(QSize(64, 64))
        self.setGridSize(QSize(100, 100))
        self.setSpacing(8)
        self.setUniformItemSizes(True)
        self.setWrapping(True)
        self.setWordWrap(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMovement(QListView.Movement.Static)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)

        # Thumbnail delegate with ghost support for cut files
        self._thumb_delegate = ThumbnailDelegate(icon_size=64, parent=self)
        self.setItemDelegate(self._thumb_delegate)

        # Drag & drop
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

        # Model
        self._fs_model = QFileSystemModel()
        self._fs_model.setRootPath(self._current_path)
        self._fs_model.setFilter(QDir.Filter.AllEntries | QDir.Filter.NoDotAndDotDot | QDir.Filter.AllDirs)
        self._fs_model.setReadOnly(False)

        # Proxy
        self._proxy = FoldersFirstProxy()
        self._proxy.setSourceModel(self._fs_model)

        self.setModel(self._proxy)
        self._set_root(self._current_path)

        self._proxy.sort(0, Qt.SortOrder.AscendingOrder)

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
        self.setRootIndex(proxy_root)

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
        seen = set()
        for proxy_idx in self.selectedIndexes():
            source_idx = self._proxy.mapToSource(proxy_idx)
            p = self._fs_model.filePath(source_idx)
            if p not in seen:
                seen.add(p)
                paths.append(p)
        return paths

    def get_item_count(self) -> int:
        return self._proxy.rowCount(self.rootIndex())

    def get_selected_size(self) -> int:
        total = 0
        for path in self.get_selected_paths():
            try:
                if os.path.isfile(path):
                    total += os.path.getsize(path)
            except OSError:
                pass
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
