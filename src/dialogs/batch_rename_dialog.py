"""Batch Rename dialog — multi-file rename with rules and live preview."""

import os
import re

from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)


class BatchRenameDialog(QDialog):
    """Multi-file batch rename with live preview."""

    def __init__(self, file_paths: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Batch Rename — {len(file_paths)} files")
        self.setMinimumSize(800, 550)
        self.setObjectName("settingsDialog")
        self._paths = sorted(file_paths)
        self._setup_ui()
        self._update_preview()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # ── Rename mode tabs ──
        self._tabs = QTabWidget()

        # Tab 1: Find & Replace
        tab_replace = QWidget()
        tr_layout = QFormLayout(tab_replace)
        self._find_text = QLineEdit()
        self._find_text.setPlaceholderText("Text to find...")
        self._find_text.textChanged.connect(self._update_preview)
        tr_layout.addRow("Find:", self._find_text)
        self._replace_text = QLineEdit()
        self._replace_text.setPlaceholderText("Replace with...")
        self._replace_text.textChanged.connect(self._update_preview)
        tr_layout.addRow("Replace:", self._replace_text)
        self._chk_regex = QCheckBox("Use regular expressions")
        self._chk_regex.toggled.connect(self._update_preview)
        tr_layout.addRow(self._chk_regex)
        self._chk_case_sensitive = QCheckBox("Case sensitive")
        self._chk_case_sensitive.setChecked(True)
        self._chk_case_sensitive.toggled.connect(self._update_preview)
        tr_layout.addRow(self._chk_case_sensitive)
        self._tabs.addTab(tab_replace, "Find && Replace")

        # Tab 2: Case Conversion
        tab_case = QWidget()
        tc_layout = QFormLayout(tab_case)
        self._combo_case = QComboBox()
        self._combo_case.addItems(
            [
                "UPPERCASE",
                "lowercase",
                "Title Case",
                "Sentence case",
            ]
        )
        self._combo_case.currentIndexChanged.connect(self._update_preview)
        tc_layout.addRow("Convert to:", self._combo_case)
        self._chk_case_ext = QCheckBox("Also convert extension")
        self._chk_case_ext.toggled.connect(self._update_preview)
        tc_layout.addRow(self._chk_case_ext)
        self._tabs.addTab(tab_case, "Case")

        # Tab 3: Numbering
        tab_num = QWidget()
        tn_layout = QFormLayout(tab_num)
        self._num_prefix = QLineEdit()
        self._num_prefix.setPlaceholderText("e.g., Photo_")
        self._num_prefix.textChanged.connect(self._update_preview)
        tn_layout.addRow("Prefix:", self._num_prefix)
        self._num_start = QSpinBox()
        self._num_start.setRange(0, 99999)
        self._num_start.setValue(1)
        self._num_start.valueChanged.connect(self._update_preview)
        tn_layout.addRow("Start at:", self._num_start)
        self._num_digits = QSpinBox()
        self._num_digits.setRange(1, 8)
        self._num_digits.setValue(3)
        self._num_digits.valueChanged.connect(self._update_preview)
        tn_layout.addRow("Digits:", self._num_digits)
        self._num_suffix = QLineEdit()
        self._num_suffix.setPlaceholderText("e.g., _final")
        self._num_suffix.textChanged.connect(self._update_preview)
        tn_layout.addRow("Suffix:", self._num_suffix)
        self._chk_keep_ext = QCheckBox("Keep original extension")
        self._chk_keep_ext.setChecked(True)
        self._chk_keep_ext.toggled.connect(self._update_preview)
        tn_layout.addRow(self._chk_keep_ext)
        self._tabs.addTab(tab_num, "Numbering")

        # Tab 4: Add Prefix/Suffix
        tab_fix = QWidget()
        tf_layout = QFormLayout(tab_fix)
        self._add_prefix = QLineEdit()
        self._add_prefix.setPlaceholderText("Text to add before filename")
        self._add_prefix.textChanged.connect(self._update_preview)
        tf_layout.addRow("Add prefix:", self._add_prefix)
        self._add_suffix = QLineEdit()
        self._add_suffix.setPlaceholderText("Text to add after filename (before ext)")
        self._add_suffix.textChanged.connect(self._update_preview)
        tf_layout.addRow("Add suffix:", self._add_suffix)
        self._tabs.addTab(tab_fix, "Prefix/Suffix")

        # Tab 5: Extension
        tab_ext = QWidget()
        te_layout = QFormLayout(tab_ext)
        self._new_ext = QLineEdit()
        self._new_ext.setPlaceholderText("e.g., txt (without dot)")
        self._new_ext.textChanged.connect(self._update_preview)
        te_layout.addRow("New extension:", self._new_ext)
        self._tabs.addTab(tab_ext, "Extension")

        self._tabs.currentChanged.connect(self._update_preview)
        layout.addWidget(self._tabs)

        # ── Preview tree ──
        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(["Original Name", "New Name"])
        self._tree.setAlternatingRowColors(True)
        self._tree.setRootIsDecorated(False)
        self._tree.header().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self._tree, stretch=1)

        # ── Buttons ──
        btn_row = QHBoxLayout()
        self._lbl_status = QLabel("")
        btn_row.addWidget(self._lbl_status, stretch=1)

        btn_rename = QPushButton("Rename")
        btn_rename.setDefault(True)
        btn_rename.clicked.connect(self._do_rename)
        btn_row.addWidget(btn_rename)

        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        layout.addLayout(btn_row)

    def _compute_new_names(self) -> list[tuple[str, str]]:
        """Return list of (old_basename, new_basename) pairs."""
        tab = self._tabs.currentIndex()
        results = []

        for i, path in enumerate(self._paths):
            old_name = os.path.basename(path)
            name, ext = os.path.splitext(old_name)

            if tab == 0:  # Find & Replace
                find = self._find_text.text()
                replace = self._replace_text.text()
                if find:
                    if self._chk_regex.isChecked():
                        flags = 0 if self._chk_case_sensitive.isChecked() else re.IGNORECASE
                        try:
                            new_name = re.sub(find, replace, name, flags=flags) + ext
                        except re.error:
                            new_name = old_name
                    else:
                        if self._chk_case_sensitive.isChecked():
                            new_name = name.replace(find, replace) + ext
                        else:
                            # Case-insensitive replace without regex
                            pattern = re.escape(find)
                            new_name = re.sub(pattern, replace, name, flags=re.IGNORECASE) + ext
                else:
                    new_name = old_name

            elif tab == 1:  # Case Conversion
                mode = self._combo_case.currentIndex()
                if mode == 0:
                    converted = name.upper()
                elif mode == 1:
                    converted = name.lower()
                elif mode == 2:
                    converted = name.title()
                elif mode == 3:
                    converted = name[0].upper() + name[1:].lower() if name else name
                else:
                    converted = name

                if self._chk_case_ext.isChecked():
                    if mode == 0:
                        ext = ext.upper()
                    elif mode == 1:
                        ext = ext.lower()
                new_name = converted + ext

            elif tab == 2:  # Numbering
                prefix = self._num_prefix.text()
                start = self._num_start.value()
                digits = self._num_digits.value()
                suffix = self._num_suffix.text()
                num = str(start + i).zfill(digits)
                if self._chk_keep_ext.isChecked():
                    new_name = f"{prefix}{num}{suffix}{ext}"
                else:
                    new_name = f"{prefix}{num}{suffix}"

            elif tab == 3:  # Prefix/Suffix
                prefix = self._add_prefix.text()
                suffix = self._add_suffix.text()
                new_name = f"{prefix}{name}{suffix}{ext}"

            elif tab == 4:  # Extension
                new_ext = self._new_ext.text().strip()
                if new_ext:
                    if not new_ext.startswith("."):
                        new_ext = "." + new_ext
                    new_name = name + new_ext
                else:
                    new_name = old_name

            else:
                new_name = old_name

            results.append((old_name, new_name))

        return results

    def _update_preview(self):
        """Refresh the preview tree with computed new names."""
        self._tree.clear()
        pairs = self._compute_new_names()
        changed = 0

        for old_name, new_name in pairs:
            item = QTreeWidgetItem([old_name, new_name])
            if old_name != new_name:
                changed += 1
                item.setBackground(1, QColor(20, 184, 166, 30))
            self._tree.addTopLevelItem(item)

        self._lbl_status.setText(f"{changed} of {len(pairs)} files will be renamed")

    def _do_rename(self):
        """Execute the batch rename."""
        pairs = self._compute_new_names()
        renames = [(path, old, new) for (path, (old, new)) in zip(self._paths, pairs) if old != new]

        if not renames:
            QMessageBox.information(self, "Batch Rename", "No files to rename.")
            return

        # Check for duplicate new names
        new_names = [new for _, _, new in renames]
        if len(new_names) != len(set(new_names)):
            QMessageBox.warning(self, "Error", "Duplicate names detected. Adjust rules.")
            return

        # Check for existing files
        conflicts = []
        for path, old, new in renames:
            new_full = os.path.join(os.path.dirname(path), new)
            if os.path.exists(new_full) and new_full != path:
                conflicts.append(new)
        if conflicts:
            QMessageBox.warning(self, "Error", "These names already exist:\n" + "\n".join(conflicts[:10]))
            return

        reply = QMessageBox.question(
            self,
            "Confirm Rename",
            f"Rename {len(renames)} file(s)?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        errors = []
        for path, old, new in renames:
            try:
                new_full = os.path.join(os.path.dirname(path), new)
                os.rename(path, new_full)
            except OSError as e:
                errors.append(f"{old}: {e}")

        if errors:
            QMessageBox.warning(self, "Rename Errors", f"{len(errors)} error(s):\n" + "\n".join(errors[:10]))

        self.accept()
