"""Folder Compare & Sync dialog — compare two directories with sync options."""

import os
from dataclasses import dataclass
from enum import Enum

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)


class SyncDirection(Enum):
    LEFT_TO_RIGHT = "left_to_right"
    RIGHT_TO_LEFT = "right_to_left"
    BIDIRECTIONAL = "bidirectional"


class FileStatus(Enum):
    IDENTICAL = "identical"
    MODIFIED = "modified"  # exists both sides, different content/date
    LEFT_ONLY = "left_only"  # exists only in left
    RIGHT_ONLY = "right_only"  # exists only in right


@dataclass
class CompareEntry:
    """A single file/folder comparison result."""

    relative_path: str
    status: FileStatus
    left_size: int = 0
    right_size: int = 0
    left_mtime: float = 0.0
    right_mtime: float = 0.0
    is_dir: bool = False


class CompareWorker(QThread):
    """Background worker that compares two directory trees."""

    progress = pyqtSignal(str)  # current file being compared
    compare_done = pyqtSignal(list)  # list of CompareEntry
    error = pyqtSignal(str)

    def __init__(self, left_path: str, right_path: str, include_hidden: bool = False, parent=None):
        super().__init__(parent)
        self.left_path = left_path
        self.right_path = right_path
        self.include_hidden = include_hidden
        self._cancel = False

    def cancel(self):
        """Request cancellation — checked between paths and directories."""
        self._cancel = True

    def run(self):
        try:
            results = []
            left_files = self._scan_dir(self.left_path)
            right_files = self._scan_dir(self.right_path)

            all_paths = sorted(set(left_files.keys()) | set(right_files.keys()))

            for rel_path in all_paths:
                if self._cancel:
                    return
                self.progress.emit(rel_path)
                in_left = rel_path in left_files
                in_right = rel_path in right_files

                if in_left and in_right:
                    l_info = left_files[rel_path]
                    r_info = right_files[rel_path]
                    # Compare by size and mtime
                    if l_info["is_dir"] and r_info["is_dir"]:
                        continue  # Skip directory entries themselves
                    if l_info["size"] == r_info["size"] and abs(l_info["mtime"] - r_info["mtime"]) < 2:
                        status = FileStatus.IDENTICAL
                    else:
                        status = FileStatus.MODIFIED
                    results.append(
                        CompareEntry(
                            relative_path=rel_path,
                            status=status,
                            left_size=l_info["size"],
                            right_size=r_info["size"],
                            left_mtime=l_info["mtime"],
                            right_mtime=r_info["mtime"],
                            is_dir=l_info["is_dir"],
                        )
                    )
                elif in_left:
                    l_info = left_files[rel_path]
                    results.append(
                        CompareEntry(
                            relative_path=rel_path,
                            status=FileStatus.LEFT_ONLY,
                            left_size=l_info["size"],
                            left_mtime=l_info["mtime"],
                            is_dir=l_info["is_dir"],
                        )
                    )
                else:
                    r_info = right_files[rel_path]
                    results.append(
                        CompareEntry(
                            relative_path=rel_path,
                            status=FileStatus.RIGHT_ONLY,
                            right_size=r_info["size"],
                            right_mtime=r_info["mtime"],
                            is_dir=r_info["is_dir"],
                        )
                    )

            if not self._cancel:
                self.compare_done.emit(results)
        except Exception as e:
            self.error.emit(str(e))

    def _scan_dir(self, base_path: str) -> dict:
        """Scan directory recursively, return {relative_path: info_dict}."""
        entries = {}
        for root, dirs, files in os.walk(base_path):
            if self._cancel:
                return entries
            # Filter hidden if needed
            if not self.include_hidden:
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                files = [f for f in files if not f.startswith(".")]

            for name in files:
                full = os.path.join(root, name)
                rel = os.path.relpath(full, base_path)
                try:
                    st = os.stat(full)
                    entries[rel] = {
                        "size": st.st_size,
                        "mtime": st.st_mtime,
                        "is_dir": False,
                    }
                except OSError:
                    pass

            for name in dirs:
                full = os.path.join(root, name)
                rel = os.path.relpath(full, base_path)
                entries[rel] = {
                    "size": 0,
                    "mtime": 0,
                    "is_dir": True,
                }

        return entries


class SyncWorker(QThread):
    """Background worker that performs the actual sync operation."""

    progress = pyqtSignal(int, int, str)  # current, total, filename
    sync_done = pyqtSignal(int)  # files synced
    error = pyqtSignal(str, str)  # file, error message

    def __init__(
        self,
        entries: list,
        left_path: str,
        right_path: str,
        direction: SyncDirection,
        delete_orphans: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.entries = entries
        self.left_path = left_path
        self.right_path = right_path
        self.direction = direction
        self.delete_orphans = delete_orphans
        self._cancel = False

    def cancel(self):
        """Request cancellation — checked between entries (partial sync)."""
        self._cancel = True

    def run(self):
        import shutil

        synced = 0
        total = len(self.entries)

        for i, entry in enumerate(self.entries):
            if self._cancel:
                return
            self.progress.emit(i, total, entry.relative_path)
            left_full = os.path.join(self.left_path, entry.relative_path)
            right_full = os.path.join(self.right_path, entry.relative_path)

            try:
                if entry.status == FileStatus.IDENTICAL:
                    continue

                if entry.status == FileStatus.LEFT_ONLY:
                    if self.direction in (SyncDirection.LEFT_TO_RIGHT, SyncDirection.BIDIRECTIONAL):
                        os.makedirs(os.path.dirname(right_full), exist_ok=True)
                        if entry.is_dir:
                            os.makedirs(right_full, exist_ok=True)
                        else:
                            shutil.copy2(left_full, right_full)
                        synced += 1
                    elif self.delete_orphans and self.direction == SyncDirection.RIGHT_TO_LEFT:
                        # Delete from left since it doesn't exist on right
                        if os.path.isdir(left_full):
                            shutil.rmtree(left_full)
                        elif os.path.exists(left_full):
                            os.remove(left_full)
                        synced += 1

                elif entry.status == FileStatus.RIGHT_ONLY:
                    if self.direction in (SyncDirection.RIGHT_TO_LEFT, SyncDirection.BIDIRECTIONAL):
                        os.makedirs(os.path.dirname(left_full), exist_ok=True)
                        if entry.is_dir:
                            os.makedirs(left_full, exist_ok=True)
                        else:
                            shutil.copy2(right_full, left_full)
                        synced += 1
                    elif self.delete_orphans and self.direction == SyncDirection.LEFT_TO_RIGHT:
                        if os.path.isdir(right_full):
                            shutil.rmtree(right_full)
                        elif os.path.exists(right_full):
                            os.remove(right_full)
                        synced += 1

                elif entry.status == FileStatus.MODIFIED:
                    if self.direction == SyncDirection.LEFT_TO_RIGHT:
                        os.makedirs(os.path.dirname(right_full), exist_ok=True)
                        shutil.copy2(left_full, right_full)
                        synced += 1
                    elif self.direction == SyncDirection.RIGHT_TO_LEFT:
                        os.makedirs(os.path.dirname(left_full), exist_ok=True)
                        shutil.copy2(right_full, left_full)
                        synced += 1
                    elif self.direction == SyncDirection.BIDIRECTIONAL:
                        # Newer wins
                        if entry.left_mtime >= entry.right_mtime:
                            shutil.copy2(left_full, right_full)
                        else:
                            shutil.copy2(right_full, left_full)
                        synced += 1

            except Exception as e:
                self.error.emit(entry.relative_path, str(e))

        if not self._cancel:
            self.progress.emit(total, total, "")
            self.sync_done.emit(synced)


class FolderSyncDialog(QDialog):
    """Folder Compare & Sync dialog."""

    def __init__(self, left_path: str = "", right_path: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Folder Compare & Sync")
        self.setMinimumSize(900, 600)
        self.setObjectName("settingsDialog")
        self._results: list[CompareEntry] = []
        self._left_path = left_path
        self._right_path = right_path
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # ── Path selection ──
        paths_grp = QGroupBox("Directories")
        paths_layout = QVBoxLayout(paths_grp)

        # Left path
        left_row = QHBoxLayout()
        left_row.addWidget(QLabel("Left:"))
        self._left_edit = QLineEdit(self._left_path)
        self._left_edit.setPlaceholderText("Select left directory...")
        left_row.addWidget(self._left_edit)
        btn_left = QPushButton("Browse...")
        btn_left.clicked.connect(lambda: self._browse("left"))
        left_row.addWidget(btn_left)
        paths_layout.addLayout(left_row)

        # Right path
        right_row = QHBoxLayout()
        right_row.addWidget(QLabel("Right:"))
        self._right_edit = QLineEdit(self._right_path)
        self._right_edit.setPlaceholderText("Select right directory...")
        right_row.addWidget(self._right_edit)
        btn_right = QPushButton("Browse...")
        btn_right.clicked.connect(lambda: self._browse("right"))
        right_row.addWidget(btn_right)
        paths_layout.addLayout(right_row)

        layout.addWidget(paths_grp)

        # ── Options ──
        opts_row = QHBoxLayout()

        self._chk_hidden = QCheckBox("Include hidden files")
        opts_row.addWidget(self._chk_hidden)

        self._chk_delete = QCheckBox("Delete orphaned files")
        self._chk_delete.setToolTip("Remove files that don't exist on the source side")
        opts_row.addWidget(self._chk_delete)

        opts_row.addStretch()

        opts_row.addWidget(QLabel("Direction:"))
        self._combo_direction = QComboBox()
        self._combo_direction.addItem("Left → Right", SyncDirection.LEFT_TO_RIGHT)
        self._combo_direction.addItem("Right → Left", SyncDirection.RIGHT_TO_LEFT)
        self._combo_direction.addItem("Bidirectional (newer wins)", SyncDirection.BIDIRECTIONAL)
        opts_row.addWidget(self._combo_direction)

        layout.addLayout(opts_row)

        # ── Compare button ──
        compare_row = QHBoxLayout()
        self._btn_compare = QPushButton("Compare")
        self._btn_compare.setDefault(True)
        self._btn_compare.clicked.connect(self._run_compare)
        compare_row.addWidget(self._btn_compare)

        self._progress_label = QLabel("")
        compare_row.addWidget(self._progress_label, stretch=1)

        layout.addLayout(compare_row)

        # ── Results tree ──
        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(["File", "Status", "Left Size", "Right Size"])
        self._tree.setAlternatingRowColors(True)
        self._tree.setRootIsDecorated(False)
        self._tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self._tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self._tree.header().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self._tree.setColumnWidth(1, 120)
        self._tree.setColumnWidth(2, 100)
        self._tree.setColumnWidth(3, 100)
        layout.addWidget(self._tree, stretch=1)

        # ── Summary + sync ──
        summary_row = QHBoxLayout()
        self._lbl_summary = QLabel("")
        summary_row.addWidget(self._lbl_summary, stretch=1)

        self._btn_sync = QPushButton("Synchronize")
        self._btn_sync.setEnabled(False)
        self._btn_sync.clicked.connect(self._run_sync)
        summary_row.addWidget(self._btn_sync)

        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.close)
        summary_row.addWidget(btn_close)

        layout.addLayout(summary_row)

    def _browse(self, side: str):
        from core.portal_dialogs import get_existing_directory

        path = get_existing_directory(self, f"Select {side} directory")
        if path:
            if side == "left":
                self._left_edit.setText(path)
            else:
                self._right_edit.setText(path)

    def _run_compare(self):
        left = self._left_edit.text().strip()
        right = self._right_edit.text().strip()

        if not left or not right:
            QMessageBox.warning(self, "Error", "Both directories must be specified.")
            return
        if not os.path.isdir(left):
            QMessageBox.warning(self, "Error", f"Left directory not found:\n{left}")
            return
        if not os.path.isdir(right):
            QMessageBox.warning(self, "Error", f"Right directory not found:\n{right}")
            return

        self._btn_compare.setEnabled(False)
        self._btn_sync.setEnabled(False)
        self._tree.clear()
        self._progress_label.setText("Comparing...")

        self._worker = CompareWorker(left, right, include_hidden=self._chk_hidden.isChecked())
        self._worker.progress.connect(lambda f: self._progress_label.setText(f"Scanning: {f}"))
        self._worker.compare_done.connect(self._on_compare_done)
        self._worker.error.connect(lambda e: QMessageBox.warning(self, "Error", e))
        self._worker.start()

    def _on_compare_done(self, results: list):
        self._results = results
        self._tree.clear()
        self._btn_compare.setEnabled(True)

        counts = {"identical": 0, "modified": 0, "left_only": 0, "right_only": 0}

        status_colors = {
            FileStatus.IDENTICAL: QColor(100, 200, 100, 40),
            FileStatus.MODIFIED: QColor(255, 200, 50, 60),
            FileStatus.LEFT_ONLY: QColor(100, 150, 255, 50),
            FileStatus.RIGHT_ONLY: QColor(255, 130, 80, 50),
        }

        status_labels = {
            FileStatus.IDENTICAL: "Identical",
            FileStatus.MODIFIED: "Modified",
            FileStatus.LEFT_ONLY: "Left only",
            FileStatus.RIGHT_ONLY: "Right only",
        }

        for entry in results:
            counts[entry.status.value] += 1
            item = QTreeWidgetItem()
            item.setText(0, entry.relative_path)
            item.setText(1, status_labels[entry.status])
            item.setText(2, self._fmt_size(entry.left_size) if entry.left_size else "—")
            item.setText(3, self._fmt_size(entry.right_size) if entry.right_size else "—")

            bg = status_colors.get(entry.status)
            if bg:
                for col in range(4):
                    item.setBackground(col, bg)

            self._tree.addTopLevelItem(item)

        total = len(results)
        diff = counts["modified"] + counts["left_only"] + counts["right_only"]
        self._lbl_summary.setText(
            f"{total} files compared — "
            f"{counts['identical']} identical, "
            f"{counts['modified']} modified, "
            f"{counts['left_only']} left-only, "
            f"{counts['right_only']} right-only"
        )
        self._progress_label.setText("Compare complete.")
        self._btn_sync.setEnabled(diff > 0)

    def _run_sync(self):
        if not self._results:
            return

        direction = self._combo_direction.currentData()
        diff_entries = [e for e in self._results if e.status != FileStatus.IDENTICAL]

        if not diff_entries:
            QMessageBox.information(self, "Sync", "All files are identical. Nothing to sync.")
            return

        reply = QMessageBox.question(
            self,
            "Confirm Sync",
            f"Synchronize {len(diff_entries)} file(s)?\n\n"
            f"Direction: {self._combo_direction.currentText()}\n"
            f"Delete orphans: {'Yes' if self._chk_delete.isChecked() else 'No'}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._btn_sync.setEnabled(False)
        self._btn_compare.setEnabled(False)
        self._progress_label.setText("Synchronizing...")

        self._sync_worker = SyncWorker(
            diff_entries,
            self._left_edit.text().strip(),
            self._right_edit.text().strip(),
            direction,
            delete_orphans=self._chk_delete.isChecked(),
        )
        self._sync_worker.progress.connect(lambda c, t, f: self._progress_label.setText(f"Syncing {c}/{t}: {f}"))
        self._sync_worker.sync_done.connect(self._on_sync_done)
        self._sync_worker.error.connect(lambda f, e: self._progress_label.setText(f"Error: {f} — {e}"))
        self._sync_worker.start()

    def _on_sync_done(self, count: int):
        self._btn_compare.setEnabled(True)
        self._progress_label.setText(f"Sync complete — {count} file(s) synchronized.")
        QMessageBox.information(self, "Sync Complete", f"{count} file(s) synchronized.")

    @staticmethod
    def _stop_qthread(worker):
        """Cancel a worker and wait, bounded to 2s; hard-terminate as last
        resort so the QThread is never destroyed while still running (that
        aborts Qt). quit() alone is a no-op for a run() without an event
        loop, so the workers carry an explicit cancel flag instead."""
        if worker is not None and worker.isRunning():
            if hasattr(worker, "cancel"):
                worker.cancel()
            if not worker.wait(2000):
                worker.terminate()
                worker.wait(2000)

    def closeEvent(self, event):
        """Cancel any running workers before closing."""
        self._stop_qthread(getattr(self, "_worker", None))
        self._stop_qthread(getattr(self, "_sync_worker", None))
        super().closeEvent(event)

    @staticmethod
    def _fmt_size(size: int) -> str:
        if size < 1024:
            return f"{size} B"
        elif size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        elif size < 1024**3:
            return f"{size / (1024 * 1024):.1f} MB"
        return f"{size / (1024**3):.2f} GB"
