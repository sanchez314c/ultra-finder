"""Recursive file & content search dialog powered by core.search_engine.

Runs one :class:`core.search_engine.SearchWorker` QThread per search. Results
stream into a QTableWidget (Name / Path / Match-Line / Size); double-clicking
a row emits :pyqtSignal:`navigate_requested` with the absolute path and closes
the dialog so the caller can jump to the result. The Cancel button and
``closeEvent`` both cancel the worker and wait for it to finish, so no search
thread outlives the dialog.
"""

from __future__ import annotations

import os
import re

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from core.dir_size import format_size
from core.portal_dialogs import get_existing_directory
from core.search_engine import SearchWorker

#: Worker shutdown grace period on close/cancel, in milliseconds.
_WORKER_WAIT_MS = 5000

#: Parked workers whose threads wedged: keeps the QThread object alive so a
#: late-finishing thread is never destroyed mid-run (destroying a running
#: QThread hard-aborts the process). Entries drop off via worker.finished.
_ABANDONED_WORKERS: list = []

COLUMNS = ("Name", "Path", "Match / Line", "Size")
PATH_ROLE = Qt.ItemDataRole.UserRole  # absolute path stored on the Name item


class SearchDialog(QDialog):
    """Modal recursive filename/content search over a root directory.

    Signals:
        navigate_requested(str) -- absolute path of a double-clicked result;
            emitted just before the dialog closes.
    """

    navigate_requested = pyqtSignal(str)

    def __init__(self, root_path: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Search Files & Content")
        self.setMinimumSize(780, 520)

        self._worker: SearchWorker | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # ── inputs ──
        root_row = QHBoxLayout()
        root_row.addWidget(QLabel("Search in:"))
        self.root_edit = QLineEdit(root_path)
        self.root_edit.setPlaceholderText(os.path.expanduser("~"))
        root_row.addWidget(self.root_edit, stretch=1)
        self.browse_btn = QPushButton("Browse...")
        self.browse_btn.clicked.connect(self._browse_root)
        root_row.addWidget(self.browse_btn)
        layout.addLayout(root_row)

        self.pattern_edit = QLineEdit()
        self.pattern_edit.setPlaceholderText("Filename pattern, e.g. *.py  (empty = match everything)")
        layout.addWidget(self.pattern_edit)

        self.content_edit = QLineEdit()
        self.content_edit.setPlaceholderText("Content to find inside files (optional)")
        layout.addWidget(self.content_edit)

        options_row = QHBoxLayout()
        self.case_check = QCheckBox("Case sensitive")
        self.regex_check = QCheckBox("Regex")
        options_row.addWidget(self.case_check)
        options_row.addWidget(self.regex_check)
        options_row.addStretch()
        layout.addLayout(options_row)

        # ── buttons ──
        buttons_row = QHBoxLayout()
        buttons_row.addStretch()
        self.search_btn = QPushButton("Search")
        self.search_btn.setDefault(True)
        self.search_btn.clicked.connect(self.start_search)
        buttons_row.addWidget(self.search_btn)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel_search)
        buttons_row.addWidget(self.cancel_btn)
        layout.addLayout(buttons_row)

        # ── results ──
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setSortingEnabled(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)  # Name
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)  # Path
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)  # Match / Line
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)  # Size
        self.table.itemDoubleClicked.connect(self._on_result_activated)
        layout.addWidget(self.table, stretch=1)

        self.status_label = QLabel("Ready")
        layout.addWidget(self.status_label)

        self.pattern_edit.returnPressed.connect(self.start_search)
        self.content_edit.returnPressed.connect(self.start_search)
        self.root_edit.returnPressed.connect(self.start_search)

    # ────────────────────────────────────────────────────────── actions ──

    def _browse_root(self) -> None:
        start = self.root_edit.text().strip() or os.path.expanduser("~")
        chosen = get_existing_directory(self, "Choose search folder", start)
        if chosen:
            self.root_edit.setText(chosen)

    def start_search(self) -> None:
        """Validate the inputs, then launch a fresh SearchWorker."""
        if self._worker is not None:
            self._shutdown_worker()
        root = self.root_edit.text().strip() or os.path.expanduser("~")
        content = self.content_edit.text()
        try:
            self._worker = SearchWorker(
                root,
                self.pattern_edit.text().strip(),
                content,
                case_sensitive=self.case_check.isChecked(),
                use_regex=self.regex_check.isChecked(),
            )
        except (ValueError, re.error) as exc:  # invalid root or bad regex
            self.status_label.setText(f"Invalid search: {exc}")
            return
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self.search_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.status_label.setText("Searching...")
        self._worker.result_found.connect(self._on_result_found)
        self._worker.search_error.connect(self._on_search_error)
        self._worker.search_finished.connect(self._on_search_finished)
        self._worker.start()

    def _cancel_search(self) -> None:
        """Cancel button: stop the worker; the finished signal restores the UI."""
        if self._worker is not None:
            self._worker.cancel()
            self.cancel_btn.setEnabled(False)
            self.status_label.setText("Cancelling...")

    # ────────────────────────────────────────────────── worker signals ──

    def _on_result_found(self, result: dict) -> None:
        path = result["path"]
        is_dir = bool(result.get("is_dir"))
        name_item = QTableWidgetItem(result["name"] + (os.sep if is_dir else ""))
        name_item.setData(PATH_ROLE, path)
        name_item.setToolTip(path)
        match = result.get("matched_line")
        line_no = result.get("matched_line_no")
        match_text = f"{line_no}: {match}" if line_no else (match or "")
        size_text = "" if is_dir else format_size(result.get("size", 0))
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, name_item)
        self.table.setItem(row, 1, QTableWidgetItem(os.path.dirname(path)))
        self.table.setItem(row, 2, QTableWidgetItem(match_text))
        self.table.setItem(row, 3, QTableWidgetItem(size_text))

    def _on_search_error(self, message: str) -> None:
        self.status_label.setText(f"Search error: {message}")

    def _on_search_finished(self, count: int) -> None:
        suffix = " (cancelled)" if self._worker is not None and self._worker.is_cancelled else ""
        self.status_label.setText(f"{count} result{'' if count == 1 else 's'}{suffix}")
        self.search_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.table.setSortingEnabled(True)

    def _on_result_activated(self, item: QTableWidgetItem) -> None:
        """Double-click: emit the result path and close."""
        path_item = self.table.item(item.row(), 0)
        if path_item is None:
            return
        path = path_item.data(PATH_ROLE)
        if not path:
            return
        self._shutdown_worker()
        self.navigate_requested.emit(str(path))
        self.accept()

    # ─────────────────────────────────────────────── lifecycle/cleanup ──

    def _shutdown_worker(self) -> None:
        """Cancel the worker and wait for it; detach signals if it hangs."""
        worker = self._worker
        if worker is None:
            return
        worker.cancel()
        if worker.wait(_WORKER_WAIT_MS):
            self._worker = None
        else:
            # Rare stuck worker (wedged subprocess): park it on the module
            # keep-alive list so the running thread is never garbage-collected
            # mid-run (that hard-aborts the process), drop our reference so
            # the next search starts clean, and never let a late emission
            # land on a closing dialog.
            try:
                worker.disconnect()
            except TypeError:
                pass
            _ABANDONED_WORKERS.append(worker)
            worker.finished.connect(
                lambda w=worker: _ABANDONED_WORKERS.remove(w) if w in _ABANDONED_WORKERS else None
            )
            self._worker = None

    def closeEvent(self, event) -> None:
        self._shutdown_worker()
        super().closeEvent(event)  # QDialog default -> reject() -> exits exec()

    def reject(self) -> None:
        self._shutdown_worker()
        super().reject()
