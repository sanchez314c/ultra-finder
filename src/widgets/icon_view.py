"""Icon/grid view for file browsing."""

import os
import stat

from PyQt6.QtCore import QDir, QModelIndex, QRect, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QIcon, QKeyEvent, QMouseEvent, QPainter
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QListView,
    QStyle,
    QStyleOptionViewItem,
)

from core.clipboard import FileClipboard
from core.dir_size import DirSizeToolTipModel, format_size, get_dir_size_manager
from widgets.folders_first_proxy import FoldersFirstProxy
from widgets.thumbnail_delegate import ThumbnailDelegate, _is_image_file, get_thumbnail


class SizeAwareThumbnailDelegate(ThumbnailDelegate):
    """ThumbnailDelegate that renders a second text line with the real size.

    Files show their size immediately; folders show "..." until the shared
    DirSizeManager finishes the walk, then update via size_ready.
    """

    def __init__(self, icon_size: int = 64, parent=None):
        super().__init__(icon_size, parent)
        self._sizes = get_dir_size_manager()

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex):
        path = self._resolve_path(index)
        is_cut = bool(path) and FileClipboard.instance().is_cut(path)

        if is_cut:
            painter.save()
            painter.setOpacity(0.4)

        if option.decorationPosition == QStyleOptionViewItem.Position.Top:
            self._paint_icon_mode(painter, option, index, path)
        else:
            super().paint(painter, option, index)  # list mode: base rendering

        if is_cut:
            painter.restore()

        if path:
            self._draw_tag_dot(painter, option, path)

    def _paint_icon_mode(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex, path: str):
        """Icon-on-top layout: thumbnail/icon, name line, then the size line."""
        style = option.widget.style() if option.widget else None
        if style:
            style.drawPrimitive(QStyle.PrimitiveElement.PE_PanelItemViewItem, option, painter, option.widget)

        rect = option.rect
        name = str(index.data(Qt.ItemDataRole.DisplayRole) or "")

        thumb = None
        if path and _is_image_file(path) and os.path.isfile(path):
            thumb = get_thumbnail(path, self._icon_size)

        icon_side = min(rect.width() - 8, self._icon_size)
        icon_rect = QRect(rect.x() + (rect.width() - icon_side) // 2, rect.y() + 4, icon_side, icon_side)
        if thumb:
            painter.drawPixmap(icon_rect.topLeft(), thumb)
        elif not icon_rect.isNull():
            mode = QIcon.Mode.Selected if option.state & QStyle.StateFlag.State_Selected else QIcon.Mode.Normal
            if not (option.state & QStyle.StateFlag.State_Enabled):
                mode = QIcon.Mode.Disabled
            option.icon.paint(painter, icon_rect, Qt.AlignmentFlag.AlignCenter, mode, QIcon.State.On)

        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        text_color = option.palette.color(
            option.palette.ColorRole.HighlightedText if selected else option.palette.ColorRole.Text
        )
        fm = QFontMetrics(option.font)

        # Name line directly under the icon
        y = icon_rect.bottom() + 2
        name_rect = QRect(rect.x() + 2, y, rect.width() - 4, fm.height())
        painter.setPen(text_color)
        painter.drawText(
            name_rect,
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
            fm.elidedText(name, Qt.TextElideMode.ElideMiddle, name_rect.width()),
        )

        # Size line (smaller, dimmed) under the name
        size = self._sizes.request_size(path) if path else None  # triggers async walk for folders
        size_text = format_size(size) if size is not None else "..."
        small_font = QFont(option.font)
        small_font.setPointSizeF(max(7.0, option.font.pointSizeF() - 1.5))
        small_fm = QFontMetrics(small_font)
        size_rect = QRect(rect.x() + 2, y + fm.height() + 1, rect.width() - 4, small_fm.height())
        dim = QColor(text_color)
        dim.setAlpha(180)
        painter.save()
        painter.setFont(small_font)
        painter.setPen(dim)
        painter.drawText(
            size_rect,
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
            small_fm.elidedText(size_text, Qt.TextElideMode.ElideMiddle, size_rect.width()),
        )
        painter.restore()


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
        self.setGridSize(QSize(100, 112))  # extra height for the size subtitle line
        self.setSpacing(8)
        self.setUniformItemSizes(True)
        self.setWrapping(True)
        self.setWordWrap(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMovement(QListView.Movement.Static)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)

        # Thumbnail delegate with ghost support, cut-file ghosting and a real-size subtitle
        self._thumb_delegate = SizeAwareThumbnailDelegate(icon_size=64, parent=self)
        self.setItemDelegate(self._thumb_delegate)

        # Drag & drop
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

        # Model (tooltips carry the real file/folder size)
        self._fs_model = DirSizeToolTipModel()
        self._fs_model.setRootPath(self._current_path)
        self._fs_model.setFilter(QDir.Filter.AllEntries | QDir.Filter.NoDotAndDotDot | QDir.Filter.AllDirs)
        self._fs_model.setReadOnly(False)

        # Proxy
        self._proxy = FoldersFirstProxy()
        self._proxy.setSourceModel(self._fs_model)

        self.setModel(self._proxy)
        self._fs_model.directoryLoaded.connect(self._on_directory_loaded)
        self._set_root(self._current_path)

        self._proxy.sort(0, Qt.SortOrder.AscendingOrder)

        self.doubleClicked.connect(self._on_double_clicked)
        self.selectionModel().selectionChanged.connect(lambda: self.selection_changed.emit())
        # Repaint visible items when any folder size finishes ("..." -> real size)
        get_dir_size_manager().size_ready.connect(self._on_size_ready)

    def _on_size_ready(self, _path: str, _size: int):
        self.viewport().update()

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
