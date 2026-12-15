"""Disk Usage Analyzer dialog — visualize directory sizes with sorted tree."""

import os
from dataclasses import dataclass, field

from PyQt6.QtCore import QRect, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QPainter
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)


def _human_size(nbytes: int) -> str:
    """Format bytes to human-readable string."""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(nbytes) < 1024:
            if unit == "B":
                return f"{nbytes} {unit}"
            return f"{nbytes:.1f} {unit}"
        nbytes /= 1024
    return f"{nbytes:.1f} PB"


@dataclass
class DirEntry:
    """A scanned directory entry with size info."""

    name: str
    path: str
    size: int = 0
    is_dir: bool = False
    children: list["DirEntry"] = field(default_factory=list)
    file_count: int = 0


class ScanWorker(QThread):
    """Scan a directory tree and compute sizes."""

    progress = pyqtSignal(str)  # current path being scanned
    scan_complete = pyqtSignal(object)  # DirEntry root
    error = pyqtSignal(str)

    def __init__(self, root_path: str, parent=None):
        super().__init__(parent)
        self._root = root_path
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            result = self._scan_dir(self._root)
            if not self._cancel:
                self.scan_complete.emit(result)
        except Exception as e:
            self.error.emit(str(e))

    def _scan_dir(self, path: str) -> DirEntry:
        entry = DirEntry(name=os.path.basename(path) or path, path=path, is_dir=True)
        self.progress.emit(path)

        try:
            items = os.scandir(path)
        except PermissionError:
            return entry

        for item in items:
            if self._cancel:
                return entry
            try:
                if item.is_symlink():
                    continue
                if item.is_dir(follow_symlinks=False):
                    child = self._scan_dir(item.path)
                    entry.children.append(child)
                    entry.size += child.size
                    entry.file_count += child.file_count
                elif item.is_file(follow_symlinks=False):
                    try:
                        fsize = item.stat(follow_symlinks=False).st_size
                    except OSError:
                        fsize = 0
                    child = DirEntry(name=item.name, path=item.path, size=fsize, is_dir=False)
                    entry.children.append(child)
                    entry.size += fsize
                    entry.file_count += 1
            except PermissionError:
                continue

        # Sort children by size descending
        entry.children.sort(key=lambda c: c.size, reverse=True)
        return entry


class BarDelegate(QStyledItemDelegate):
    """Draw a percentage bar in the Size column."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._total = 1

    def set_total(self, total: int):
        self._total = max(total, 1)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index):
        # Only draw bar in column 1 (Size)
        if index.column() != 1:
            super().paint(painter, option, index)
            return

        # Draw default background
        super().paint(painter, option, index)

        # Get size value from UserRole
        size = index.data(Qt.ItemDataRole.UserRole)
        if size is None or size <= 0:
            return

        ratio = min(size / self._total, 1.0)
        if ratio < 0.001:
            return

        rect = option.rect
        bar_height = max(rect.height() - 6, 4)
        bar_y = rect.y() + (rect.height() - bar_height) // 2
        bar_width = int((rect.width() - 8) * ratio)

        if bar_width < 2:
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)

        # Bar background track
        painter.setBrush(QBrush(QColor(255, 255, 255, 12)))
        painter.drawRoundedRect(QRect(rect.x() + 4, bar_y, rect.width() - 8, bar_height), 2, 2)

        # Filled bar
        if ratio > 0.9:
            color = QColor(239, 68, 68, 80)  # red
        elif ratio > 0.5:
            color = QColor(245, 158, 11, 80)  # amber
        else:
            color = QColor(20, 184, 166, 60)  # teal
        painter.setBrush(QBrush(color))
        painter.drawRoundedRect(QRect(rect.x() + 4, bar_y, bar_width, bar_height), 2, 2)

        painter.restore()


class DiskUsageDialog(QDialog):
    """Analyze and display disk usage for a directory."""

    def __init__(self, root_path: str, parent=None):
        super().__init__(parent)
        self._root_path = root_path
        self.setWindowTitle(f"Disk Usage — {os.path.basename(root_path) or root_path}")
        self.setMinimumSize(700, 520)
        self.setObjectName("settingsDialog")
        self._worker: ScanWorker | None = None
        self._root_entry: DirEntry | None = None
        self._bar_delegate = BarDelegate()
        # Cancel the worker on every close path — accept()/reject() bypass
        # closeEvent, so hook the finished signal too. (A scan starts during
        # __init__, so the worker is usually still running on early close.)
        self.finished.connect(self._stop_worker)
        self._setup_ui()
        self._start_scan()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # ── Path header ──
        header = QHBoxLayout()
        self._lbl_path = QLabel(f"<b>{self._root_path}</b>")
        self._lbl_path.setTextFormat(Qt.TextFormat.RichText)
        header.addWidget(self._lbl_path, stretch=1)

        self._btn_rescan = QPushButton("Rescan")
        self._btn_rescan.clicked.connect(self._start_scan)
        header.addWidget(self._btn_rescan)

        self._btn_up = QPushButton("Up")
        self._btn_up.clicked.connect(self._go_up)
        header.addWidget(self._btn_up)
        layout.addLayout(header)

        # ── Progress ──
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 0)  # indeterminate
        self._progress_bar.setTextVisible(True)
        self._progress_bar.setFormat("Scanning...")
        layout.addWidget(self._progress_bar)

        # ── Tree ──
        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(["Name", "Size", "Files", "%"])
        self._tree.setAlternatingRowColors(True)
        self._tree.setRootIsDecorated(True)
        self._tree.setItemDelegateForColumn(1, self._bar_delegate)
        self._tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self._tree.header().resizeSection(1, 180)
        self._tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._tree.header().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self._tree.setSortingEnabled(True)
        self._tree.sortByColumn(1, Qt.SortOrder.DescendingOrder)
        self._tree.itemDoubleClicked.connect(self._on_double_click)
        layout.addWidget(self._tree, stretch=1)

        # ── Summary + close ──
        bottom = QHBoxLayout()
        self._lbl_summary = QLabel("")
        bottom.addWidget(self._lbl_summary, stretch=1)
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        bottom.addWidget(btn_close)
        layout.addLayout(bottom)

    def _start_scan(self):
        """Launch directory scan."""
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait()

        self._tree.clear()
        self._progress_bar.setVisible(True)
        self._btn_rescan.setEnabled(False)
        self._lbl_summary.setText("Scanning...")

        self._worker = ScanWorker(self._root_path, parent=self)
        self._worker.progress.connect(self._on_scan_progress)
        self._worker.scan_complete.connect(self._on_scan_complete)
        self._worker.error.connect(self._on_scan_error)
        self._worker.start()

    def _on_scan_progress(self, path: str):
        short = path
        if len(short) > 80:
            short = "..." + short[-77:]
        self._progress_bar.setFormat(f"Scanning: {short}")

    def _on_scan_complete(self, root_entry: DirEntry):
        self._root_entry = root_entry
        self._progress_bar.setVisible(False)
        self._btn_rescan.setEnabled(True)
        self._bar_delegate.set_total(max(root_entry.size, 1))
        self._populate_tree(root_entry)
        self._lbl_summary.setText(f"Total: {_human_size(root_entry.size)} in {root_entry.file_count:,} files")

    def _on_scan_error(self, error: str):
        self._progress_bar.setVisible(False)
        self._btn_rescan.setEnabled(True)
        self._lbl_summary.setText(f"Error: {error}")

    def _populate_tree(self, root: DirEntry, depth_limit: int = 3):
        """Build tree items from scan results."""
        self._tree.clear()
        self._tree.setSortingEnabled(False)

        for child in root.children:
            item = self._make_item(child, root.size)
            self._tree.addTopLevelItem(item)
            if child.is_dir and depth_limit > 1:
                self._add_children(item, child, root.size, depth_limit - 1)

        self._tree.setSortingEnabled(True)
        self._tree.sortByColumn(1, Qt.SortOrder.DescendingOrder)

        # Expand top-level directories
        for i in range(min(self._tree.topLevelItemCount(), 10)):
            self._tree.topLevelItem(i).setExpanded(True)

    def _add_children(self, parent_item: QTreeWidgetItem, entry: DirEntry, total_size: int, depth: int):
        for child in entry.children:
            item = self._make_item(child, total_size)
            parent_item.addChild(item)
            if child.is_dir and depth > 1:
                self._add_children(item, child, total_size, depth - 1)

    def _make_item(self, entry: DirEntry, total_size: int) -> QTreeWidgetItem:
        pct = (entry.size / max(total_size, 1)) * 100
        pct_str = f"{pct:.1f}%" if pct >= 0.1 else "<0.1%"

        item = QTreeWidgetItem()
        item.setText(0, ("📁 " if entry.is_dir else "📄 ") + entry.name)
        item.setText(1, _human_size(entry.size))
        item.setText(2, f"{entry.file_count:,}" if entry.is_dir else "")
        item.setText(3, pct_str)

        # Store size for sorting and bar delegate
        item.setData(1, Qt.ItemDataRole.UserRole, entry.size)
        item.setData(0, Qt.ItemDataRole.UserRole, entry.path)
        item.setData(0, Qt.ItemDataRole.UserRole + 1, entry.is_dir)

        # Color large items
        if pct > 50:
            item.setForeground(3, QColor(239, 68, 68))
        elif pct > 20:
            item.setForeground(3, QColor(245, 158, 11))

        return item

    def _on_double_click(self, item: QTreeWidgetItem, column: int):
        """Double-click on directory to navigate into it."""
        is_dir = item.data(0, Qt.ItemDataRole.UserRole + 1)
        if is_dir:
            path = item.data(0, Qt.ItemDataRole.UserRole)
            self._root_path = path
            self._lbl_path.setText(f"<b>{self._root_path}</b>")
            self.setWindowTitle(f"Disk Usage — {os.path.basename(path) or path}")
            self._start_scan()

    def _go_up(self):
        """Navigate to parent directory."""
        parent = os.path.dirname(self._root_path)
        if parent and parent != self._root_path:
            self._root_path = parent
            self._lbl_path.setText(f"<b>{self._root_path}</b>")
            self.setWindowTitle(f"Disk Usage — {os.path.basename(parent) or parent}")
            self._start_scan()

    def _stop_worker(self):
        """Cancel the scan worker and wait, bounded so closing never hangs."""
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            if not self._worker.wait(2000):
                self._worker.terminate()
                self._worker.wait(2000)

    def closeEvent(self, event):
        self._stop_worker()
        super().closeEvent(event)
