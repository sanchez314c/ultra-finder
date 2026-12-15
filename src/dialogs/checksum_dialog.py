"""Checksum Calculator dialog — compute and verify file hashes."""

import hashlib
import os

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

ALGORITHMS = ["MD5", "SHA-1", "SHA-256", "SHA-512"]
_ALGO_MAP = {
    "MD5": "md5",
    "SHA-1": "sha1",
    "SHA-256": "sha256",
    "SHA-512": "sha512",
}
CHUNK_SIZE = 1 << 16  # 64 KB


class HashWorker(QThread):
    """Compute hashes for a list of files in background."""

    progress = pyqtSignal(int, int, str)  # current, total, filename
    file_result = pyqtSignal(str, str, str)  # path, algo, hex_digest
    finished_all = pyqtSignal()
    error = pyqtSignal(str, str)  # path, error message

    def __init__(self, paths: list[str], algorithm: str, parent=None):
        super().__init__(parent)
        self._paths = paths
        self._algo = _ALGO_MAP.get(algorithm, "sha256")
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        total = len(self._paths)
        for idx, path in enumerate(self._paths):
            if self._cancel:
                return
            basename = os.path.basename(path)
            self.progress.emit(idx, total, basename)
            try:
                h = hashlib.new(self._algo)
                with open(path, "rb") as f:
                    while True:
                        chunk = f.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        if self._cancel:
                            return
                        h.update(chunk)
                self.file_result.emit(path, self._algo, h.hexdigest())
            except OSError as e:
                self.error.emit(path, str(e))

        self.progress.emit(total, total, "")
        self.finished_all.emit()


class ChecksumDialog(QDialog):
    """Compute and verify checksums for selected files."""

    def __init__(self, file_paths: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Checksum Calculator — {len(file_paths)} file(s)")
        self.setMinimumSize(750, 480)
        self.setObjectName("settingsDialog")
        self._paths = sorted(file_paths)
        self._worker: HashWorker | None = None
        self._results: dict[str, str] = {}  # path -> hex digest
        # Cancel the worker on every close path — accept()/reject() bypass
        # closeEvent, so hook the finished signal too.
        self.finished.connect(self._stop_worker)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # ── Controls ──
        ctrl = QHBoxLayout()

        ctrl.addWidget(QLabel("Algorithm:"))
        self._combo_algo = QComboBox()
        self._combo_algo.addItems(ALGORITHMS)
        self._combo_algo.setCurrentIndex(2)  # SHA-256 default
        ctrl.addWidget(self._combo_algo)

        self._btn_compute = QPushButton("Compute")
        self._btn_compute.setDefault(True)
        self._btn_compute.clicked.connect(self._start_compute)
        ctrl.addWidget(self._btn_compute)

        self._btn_copy_all = QPushButton("Copy All")
        self._btn_copy_all.setEnabled(False)
        self._btn_copy_all.clicked.connect(self._copy_all)
        ctrl.addWidget(self._btn_copy_all)

        ctrl.addStretch()
        layout.addLayout(ctrl)

        # ── Progress ──
        self._progress = QProgressBar()
        self._progress.setTextVisible(True)
        self._progress.setVisible(False)
        layout.addWidget(self._progress)

        # ── Results tree ──
        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(["File", "Checksum"])
        self._tree.setAlternatingRowColors(True)
        self._tree.setRootIsDecorated(False)
        self._tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._on_context_menu)

        # Populate with file names
        for path in self._paths:
            item = QTreeWidgetItem([os.path.basename(path), "—"])
            item.setData(0, Qt.ItemDataRole.UserRole, path)
            self._tree.addTopLevelItem(item)

        layout.addWidget(self._tree, stretch=1)

        # ── Verify section ──
        verify_grp = QGroupBox("Verify")
        vf_layout = QFormLayout(verify_grp)
        self._verify_input = QLineEdit()
        self._verify_input.setPlaceholderText("Paste expected hash to verify against computed results...")
        self._verify_input.textChanged.connect(self._verify_hash)
        vf_layout.addRow("Expected:", self._verify_input)
        self._verify_label = QLabel("")
        vf_layout.addRow(self._verify_label)
        layout.addWidget(verify_grp)

        # ── Close ──
        btn_row = QHBoxLayout()
        self._lbl_status = QLabel(f"{len(self._paths)} file(s) selected")
        btn_row.addWidget(self._lbl_status, stretch=1)
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

    def _start_compute(self):
        """Launch hash computation."""
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait()

        self._results.clear()
        self._btn_compute.setEnabled(False)
        self._btn_copy_all.setEnabled(False)
        self._progress.setVisible(True)
        self._progress.setValue(0)
        self._progress.setMaximum(len(self._paths))

        # Reset tree
        for i in range(self._tree.topLevelItemCount()):
            self._tree.topLevelItem(i).setText(1, "computing...")
            self._tree.topLevelItem(i).setBackground(1, QColor(0, 0, 0, 0))

        algo = self._combo_algo.currentText()
        self._worker = HashWorker(self._paths, algo, parent=self)
        self._worker.progress.connect(self._on_progress)
        self._worker.file_result.connect(self._on_result)
        self._worker.error.connect(self._on_error)
        self._worker.finished_all.connect(self._on_finished)
        self._worker.start()

    def _on_progress(self, current: int, total: int, filename: str):
        self._progress.setValue(current)
        if filename:
            self._lbl_status.setText(f"Computing: {filename}")

    def _on_result(self, path: str, algo: str, digest: str):
        self._results[path] = digest
        for i in range(self._tree.topLevelItemCount()):
            item = self._tree.topLevelItem(i)
            if item.data(0, Qt.ItemDataRole.UserRole) == path:
                item.setText(1, digest)
                break

    def _on_error(self, path: str, error: str):
        for i in range(self._tree.topLevelItemCount()):
            item = self._tree.topLevelItem(i)
            if item.data(0, Qt.ItemDataRole.UserRole) == path:
                item.setText(1, f"ERROR: {error}")
                item.setBackground(1, QColor(239, 68, 68, 40))
                break

    def _on_finished(self):
        self._btn_compute.setEnabled(True)
        self._btn_copy_all.setEnabled(True)
        self._progress.setVisible(False)
        self._lbl_status.setText(f"Computed {len(self._results)} checksum(s)")
        self._verify_hash()

    def _copy_all(self):
        """Copy all results to clipboard in standard checksum format."""
        lines = []
        for i in range(self._tree.topLevelItemCount()):
            item = self._tree.topLevelItem(i)
            digest = item.text(1)
            if digest and not digest.startswith("ERROR") and digest != "—":
                path = item.data(0, Qt.ItemDataRole.UserRole)
                lines.append(f"{digest}  {os.path.basename(path)}")

        if lines:
            clipboard = QApplication.clipboard()
            clipboard.setText("\n".join(lines))
            self._lbl_status.setText(f"Copied {len(lines)} checksum(s) to clipboard")

    def _on_context_menu(self, pos):
        """Right-click to copy single checksum."""
        item = self._tree.itemAt(pos)
        if item:
            digest = item.text(1)
            if digest and not digest.startswith("ERROR") and digest != "—":
                clipboard = QApplication.clipboard()
                clipboard.setText(digest)
                self._lbl_status.setText("Copied to clipboard")

    def _verify_hash(self):
        """Compare pasted hash against results."""
        expected = self._verify_input.text().strip().lower()
        if not expected or not self._results:
            self._verify_label.setText("")
            # Clear highlights
            for i in range(self._tree.topLevelItemCount()):
                item = self._tree.topLevelItem(i)
                if not item.text(1).startswith("ERROR"):
                    item.setBackground(1, QColor(0, 0, 0, 0))
            return

        matches = []
        for i in range(self._tree.topLevelItemCount()):
            item = self._tree.topLevelItem(i)
            path = item.data(0, Qt.ItemDataRole.UserRole)
            digest = self._results.get(path, "")
            if digest.lower() == expected:
                matches.append(os.path.basename(path))
                item.setBackground(1, QColor(20, 184, 166, 50))
            else:
                if digest:
                    item.setBackground(1, QColor(239, 68, 68, 30))
                else:
                    item.setBackground(1, QColor(0, 0, 0, 0))

        if matches:
            self._verify_label.setText(f"<span style='color:#14b8a6'>✓ MATCH: {', '.join(matches)}</span>")
        else:
            self._verify_label.setText("<span style='color:#ef4444'>✗ No match found</span>")

    def _stop_worker(self):
        """Cancel the hash worker and wait, bounded so closing never hangs."""
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            if not self._worker.wait(2000):
                self._worker.terminate()
                self._worker.wait(2000)

    def closeEvent(self, event):
        self._stop_worker()
        super().closeEvent(event)
