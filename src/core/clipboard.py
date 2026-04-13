"""File clipboard for cut/copy/paste operations with ghost visual tracking."""

import os
from enum import Enum

from PyQt6.QtCore import QObject, pyqtSignal


class ClipboardMode(Enum):
    COPY = "copy"
    CUT = "cut"


class FileClipboard(QObject):
    """Manages file cut/copy/paste state.

    Cut files are tracked so views can render them at 50% opacity (ghosted).
    """

    # Emitted when clipboard contents change (views should update ghost rendering)
    clipboard_changed = pyqtSignal()
    # Emitted when a paste operation needs to be queued
    paste_requested = pyqtSignal(list, str, str)  # sources, destination, mode ("copy"/"cut")

    _instance = None

    @classmethod
    def instance(cls) -> "FileClipboard":
        """Singleton access."""
        if cls._instance is None:
            cls._instance = FileClipboard()
        return cls._instance

    def __init__(self, parent=None):
        if FileClipboard._instance is not None:
            raise RuntimeError("Use FileClipboard.instance()")
        super().__init__(parent)
        self._paths: list[str] = []
        self._mode: ClipboardMode = ClipboardMode.COPY
        FileClipboard._instance = self

    def cut(self, paths: list[str]):
        """Mark files for cut (move). Views should ghost these paths."""
        self._paths = [p for p in paths if os.path.exists(p)]
        self._mode = ClipboardMode.CUT
        self.clipboard_changed.emit()

    def copy(self, paths: list[str]):
        """Mark files for copy."""
        self._paths = [p for p in paths if os.path.exists(p)]
        self._mode = ClipboardMode.COPY
        self.clipboard_changed.emit()

    def paste(self, destination: str):
        """Execute paste to destination directory. Emits paste_requested for the queue."""
        if not self._paths or not os.path.isdir(destination):
            return

        self.paste_requested.emit(list(self._paths), destination, self._mode.value)

        # Clear cut state after paste (cut is one-shot)
        if self._mode == ClipboardMode.CUT:
            self._paths = []
            self._mode = ClipboardMode.COPY
            self.clipboard_changed.emit()

    def is_cut(self, path: str) -> bool:
        """Check if a path is marked for cut (should be ghosted)."""
        return self._mode == ClipboardMode.CUT and path in self._paths

    def has_content(self) -> bool:
        return len(self._paths) > 0

    def get_paths(self) -> list[str]:
        return list(self._paths)

    def get_mode(self) -> ClipboardMode:
        return self._mode

    def clear(self):
        """Clear clipboard state."""
        self._paths = []
        self._mode = ClipboardMode.COPY
        self.clipboard_changed.emit()
