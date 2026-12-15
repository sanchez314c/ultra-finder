"""Drop Stack — staging area for collecting files before batch copy/move."""

import os

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QPainter
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QStyle,
    QStyleOption,
    QVBoxLayout,
    QWidget,
)


class DropStack(QWidget):
    """Staging area where users can collect files from multiple locations
    before performing a batch copy or move to a target directory.

    Accepts drag-and-drop or programmatic additions. Shows file count and
    total size. Emits signals for copy/move operations.
    """

    copy_requested = pyqtSignal(list, str)  # sources, destination
    move_requested = pyqtSignal(list, str)  # sources, destination
    cleared = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dropStack")
        self.setAutoFillBackground(True)
        self.setAcceptDrops(True)
        self._paths: list[str] = []
        self._setup_ui()

    def paintEvent(self, event):
        opt = QStyleOption()
        opt.initFrom(self)
        p = QPainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)
        super().paintEvent(event)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        # Header
        header = QHBoxLayout()
        title = QLabel("Drop Stack")
        title.setObjectName("dropStackTitle")
        title.setStyleSheet("font-weight: bold; font-size: 11px;")
        header.addWidget(title)
        header.addStretch()

        self._lbl_count = QLabel("0 files")
        self._lbl_count.setStyleSheet("font-size: 10px; color: #8a8a9a;")
        header.addWidget(self._lbl_count)
        layout.addLayout(header)

        # File list
        self._list = QListWidget()
        self._list.setObjectName("dropStackList")
        self._list.setAlternatingRowColors(True)
        self._list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self._list.setDragDropMode(QListWidget.DragDropMode.NoDragDrop)
        self._list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list.customContextMenuRequested.connect(self._on_context_menu)
        layout.addWidget(self._list, stretch=1)

        # Size label
        self._lbl_size = QLabel("")
        self._lbl_size.setStyleSheet("font-size: 10px; color: #8a8a9a;")
        layout.addWidget(self._lbl_size)

        # Action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(4)

        self._btn_copy = QPushButton("Copy To...")
        self._btn_copy.setEnabled(False)
        self._btn_copy.clicked.connect(self._do_copy)
        btn_row.addWidget(self._btn_copy)

        self._btn_move = QPushButton("Move To...")
        self._btn_move.setEnabled(False)
        self._btn_move.clicked.connect(self._do_move)
        btn_row.addWidget(self._btn_move)

        self._btn_clear = QPushButton("Clear")
        self._btn_clear.setEnabled(False)
        self._btn_clear.clicked.connect(self.clear)
        btn_row.addWidget(self._btn_clear)

        layout.addLayout(btn_row)

    def add_paths(self, paths: list[str]):
        """Add file/folder paths to the stack (deduplicates)."""
        for path in paths:
            if path not in self._paths and os.path.exists(path):
                self._paths.append(path)
                basename = os.path.basename(path)
                item = QListWidgetItem(basename)
                item.setData(Qt.ItemDataRole.UserRole, path)
                item.setToolTip(path)
                if os.path.isdir(path):
                    item.setText("📁 " + basename)
                else:
                    item.setText("📄 " + basename)
                self._list.addItem(item)
        self._update_info()

    def remove_selected(self):
        """Remove selected items from the stack."""
        for item in self._list.selectedItems():
            path = item.data(Qt.ItemDataRole.UserRole)
            if path in self._paths:
                self._paths.remove(path)
            self._list.takeItem(self._list.row(item))
        self._update_info()

    def clear(self):
        """Clear the entire stack."""
        self._paths.clear()
        self._list.clear()
        self._update_info()
        self.cleared.emit()

    def get_paths(self) -> list[str]:
        """Return all staged paths."""
        return list(self._paths)

    def count(self) -> int:
        return len(self._paths)

    def _update_info(self):
        """Update count and size labels."""
        n = len(self._paths)
        self._lbl_count.setText(f"{n} file{'s' if n != 1 else ''}")
        self._btn_copy.setEnabled(n > 0)
        self._btn_move.setEnabled(n > 0)
        self._btn_clear.setEnabled(n > 0)

        total_size = 0
        for path in self._paths:
            try:
                if os.path.isfile(path):
                    total_size += os.path.getsize(path)
                elif os.path.isdir(path):
                    for root, dirs, files in os.walk(path):
                        for f in files:
                            try:
                                total_size += os.path.getsize(os.path.join(root, f))
                            except OSError:
                                pass
            except OSError:
                pass

        self._lbl_size.setText(self._format_size(total_size))

    def _do_copy(self):
        """Open folder dialog and emit copy_requested (explicit user action)."""
        from core.portal_dialogs import get_existing_directory

        dest = get_existing_directory(self, "Copy To...", os.path.expanduser("~"))
        if dest:
            self.copy_requested.emit(list(self._paths), dest)

    def _do_move(self):
        """Open folder dialog and emit move_requested (explicit user action)."""
        from core.portal_dialogs import get_existing_directory

        dest = get_existing_directory(self, "Move To...", os.path.expanduser("~"))
        if dest:
            self.move_requested.emit(list(self._paths), dest)
            self.clear()  # Clear after move

    def _on_context_menu(self, pos):
        """Right-click menu: remove selected, clear all."""
        menu = QMenu(self)
        if self._list.selectedItems():
            act = menu.addAction("Remove Selected")
            act.triggered.connect(self.remove_selected)
        if self._paths:
            act = menu.addAction("Clear All")
            act.triggered.connect(self.clear)
        if not menu.isEmpty():
            menu.exec(self._list.mapToGlobal(pos))

    # ── Drag and drop ──
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        urls = event.mimeData().urls()
        paths = [url.toLocalFile() for url in urls if url.isLocalFile()]
        if paths:
            self.add_paths(paths)
            event.acceptProposedAction()

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        if size_bytes == 0:
            return ""
        from utils import format_size

        return format_size(size_bytes)
