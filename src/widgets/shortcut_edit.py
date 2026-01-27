"""ShortcutEdit — custom QKeySequenceEdit wrapper with clear/reset/conflict detection."""

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QHBoxLayout, QKeySequenceEdit, QPushButton, QToolTip, QWidget


class ShortcutEdit(QWidget):
    """Inline shortcut editor with clear and reset-to-default buttons."""

    shortcut_changed = pyqtSignal(str, str)  # action_name, new_shortcut

    def __init__(self, action_name: str, current: str, default: str, all_shortcuts: dict, parent=None):
        super().__init__(parent)
        self._action = action_name
        self._default = default
        self._all_shortcuts = all_shortcuts

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self._editor = QKeySequenceEdit()
        self._editor.setKeySequence(QKeySequence(current))
        self._editor.setMaximumWidth(180)
        self._editor.keySequenceChanged.connect(self._on_changed)
        layout.addWidget(self._editor)

        clear_btn = QPushButton("Clear")
        clear_btn.setFixedWidth(48)
        clear_btn.setToolTip("Remove shortcut")
        clear_btn.clicked.connect(self._clear)
        layout.addWidget(clear_btn)

        reset_btn = QPushButton("Reset")
        reset_btn.setFixedWidth(48)
        reset_btn.setToolTip(f"Reset to default: {default}")
        reset_btn.clicked.connect(self._reset)
        layout.addWidget(reset_btn)

    def _on_changed(self, sequence: QKeySequence):
        text = sequence.toString()
        if not text:
            return

        # Check for conflicts
        for name, shortcut in self._all_shortcuts.items():
            if name != self._action and shortcut == text:
                QToolTip.showText(
                    self._editor.mapToGlobal(self._editor.rect().center()),
                    f"Conflict: '{text}' is already assigned to '{name}'",
                )
                # Still allow it — user can resolve
                break

        self._all_shortcuts[self._action] = text
        self.shortcut_changed.emit(self._action, text)

    def _clear(self):
        self._editor.clear()
        self._all_shortcuts[self._action] = ""
        self.shortcut_changed.emit(self._action, "")

    def _reset(self):
        self._editor.setKeySequence(QKeySequence(self._default))
        self._all_shortcuts[self._action] = self._default
        self.shortcut_changed.emit(self._action, self._default)

    def current_shortcut(self) -> str:
        return self._editor.keySequence().toString()
