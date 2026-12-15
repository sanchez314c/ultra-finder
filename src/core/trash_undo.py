"""Safe XDG Trash operations plus an undo/redo stack for destructive file ops.

``move_to_trash`` uses ``gio trash`` when available and falls back to a
pure-Python XDG Trash implementation (``<trash>/files`` + ``.trashinfo`` sidecar
files) that follows the FreeDesktop Trash specification. Passing an explicit
``trash_root`` always uses the Python implementation, which keeps the operation
testable and the destination exact.

``UndoStack`` records rename / move / trash operations performed by the caller
and can revert (undo) or re-apply (redo) them, LIFO order.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote, unquote

from PyQt6.QtCore import QObject, pyqtSignal

#: ``gio trash`` must finish within this many seconds.
GIO_TIMEOUT_S = 10

_gio_ok: bool | None = None


def default_trash_root() -> str:
    """XDG trash directory for the current user (``$XDG_DATA_HOME/Trash``)."""
    data_home = os.environ.get("XDG_DATA_HOME")
    if not data_home:
        data_home = os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(data_home, "Trash")


def gio_available() -> bool:
    """True when the ``gio`` CLI is installed (checked once, then cached)."""
    global _gio_ok
    if _gio_ok is None:
        _gio_ok = shutil.which("gio") is not None
    return _gio_ok


def move_to_trash(path: str, trash_root: str | None = None) -> str | None:
    """Move *path* to the XDG trash.

    Returns the final trashed location so callers can undo later, or None when
    the file was trashed but the destination could not be determined (gio ran
    but we could not find the entry). Raises FileNotFoundError for missing paths.

    With ``trash_root`` set, the pure-Python XDG implementation is used and the
    return value is always exact.
    """
    path = os.path.abspath(path)
    if not os.path.lexists(path):
        raise FileNotFoundError(path)
    if trash_root is None and gio_available():
        return _gio_trash(path)
    return _python_trash(path, trash_root or default_trash_root())


def restore_from_trash(trashed_path: str, original_path: str) -> None:
    """Move a trashed entry back to *original_path* and drop its .trashinfo."""
    trashed_path = os.path.abspath(trashed_path)
    original_path = os.path.abspath(original_path)
    if not os.path.lexists(trashed_path):
        raise FileNotFoundError(trashed_path)
    if os.path.lexists(original_path):
        raise FileExistsError(original_path)
    os.makedirs(os.path.dirname(original_path), exist_ok=True)
    try:
        os.rename(trashed_path, original_path)
    except OSError:
        shutil.move(trashed_path, original_path)
    info = info_file_for(trashed_path)
    if info:
        try:
            os.remove(info)
        except OSError:
            pass


def info_file_for(trashed_path: str) -> str | None:
    """Path of the .trashinfo sidecar for a trashed entry, if it exists."""
    files_dir = os.path.dirname(os.path.abspath(trashed_path))
    trash_root = os.path.dirname(files_dir)
    info = os.path.join(trash_root, "info", os.path.basename(trashed_path) + ".trashinfo")
    return info if os.path.isfile(info) else None


def read_trash_info(trashed_path: str) -> dict | None:
    """Parse the .trashinfo sidecar of a trashed entry.

    Returns {"path": original absolute path, "deletion_date": raw string}
    or None when the sidecar is missing or malformed.
    """
    info = info_file_for(trashed_path)
    if not info:
        return None
    fields: dict[str, str] = {}
    try:
        with open(info, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if "=" in line:
                    key, _, value = line.partition("=")
                    fields[key.strip()] = value.strip()
    except OSError:
        return None
    if "Path" not in fields:
        return None
    return {
        "path": unquote(fields["Path"]),
        "deletion_date": fields.get("DeletionDate", ""),
    }


# --------------------------------------------------------------------- internals


def _gio_trash(path: str) -> str | None:
    """Trash via gio; on failure fall back to the Python implementation."""
    try:
        proc = subprocess.run(
            ["gio", "trash", path],
            capture_output=True,
            text=True,
            timeout=GIO_TIMEOUT_S,
        )
    except (OSError, subprocess.TimeoutExpired):
        return _python_trash(path, default_trash_root())
    if proc.returncode != 0:
        return _python_trash(path, default_trash_root())
    return _find_gio_trashed(path)


def _find_gio_trashed(path: str) -> str | None:
    """Best-effort lookup of the entry gio just created (newest name match)."""
    files_dir = os.path.join(default_trash_root(), "files")
    if not os.path.isdir(files_dir):
        return None
    base = os.path.basename(path.rstrip(os.sep))
    best: str | None = None
    best_mtime = -1.0
    for entry in os.listdir(files_dir):
        if entry != base and not entry.startswith(base + "."):
            continue
        candidate = os.path.join(files_dir, entry)
        try:
            mtime = os.path.getmtime(candidate)
        except OSError:
            continue
        if mtime > best_mtime:
            best, best_mtime = candidate, mtime
    return best


def _python_trash(path: str, trash_root: str) -> str:
    """XDG-spec trash move: <root>/files/<name> plus <root>/info/<name>.trashinfo."""
    files_dir = os.path.join(trash_root, "files")
    info_dir = os.path.join(trash_root, "info")
    os.makedirs(files_dir, exist_ok=True)
    os.makedirs(info_dir, exist_ok=True)
    base = os.path.basename(path.rstrip(os.sep)) or path
    name = base
    counter = 2
    while os.path.lexists(os.path.join(files_dir, name)):
        name = f"{base}.{counter}"
        counter += 1
    dest = os.path.join(files_dir, name)
    try:
        os.rename(path, dest)
    except OSError:  # cross-device
        shutil.move(path, dest)
    info_path = os.path.join(info_dir, name + ".trashinfo")
    with open(info_path, "w", encoding="utf-8") as fh:
        fh.write("[Trash Info]\n")
        fh.write(f"Path={quote(path, safe='/')}\n")
        fh.write(f"DeletionDate={datetime.now().strftime('%Y-%m-%dT%H:%M:%S')}\n")
    return dest


# ------------------------------------------------------------------- UndoStack


@dataclass
class FileOperation:
    """One recorded user-visible file operation."""

    kind: str  # "rename" | "move" | "trash"
    src: str  # original path (rename/move: before; trash: the trashed file)
    dest: str  # new path (rename/move) or trashed location (trash)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "src": self.src, "dest": self.dest}


class UndoStack(QObject):
    """Records file operations and undoes/redoes them (LIFO).

    The caller performs the actual rename/move/trash, then records it here.
    """

    stack_changed = pyqtSignal()
    undone = pyqtSignal(dict)
    redone = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._undo: list[FileOperation] = []
        self._redo: list[FileOperation] = []

    # ------------------------------------------------------------- recording

    def record_rename(self, src: str, dest: str):
        self._push(FileOperation("rename", src, dest))

    def record_move(self, src: str, dest: str):
        self._push(FileOperation("move", src, dest))

    def record_trash(self, src: str, trashed_path: str):
        self._push(FileOperation("trash", src, trashed_path))

    def _push(self, op: FileOperation):
        self._undo.append(op)
        self._redo.clear()  # a new operation invalidates the redo branch
        self.stack_changed.emit()

    # ---------------------------------------------------------------- state

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def clear(self):
        self._undo.clear()
        self._redo.clear()
        self.stack_changed.emit()

    # ----------------------------------------------------------- undo / redo

    def undo(self) -> FileOperation:
        if not self._undo:
            raise IndexError("undo stack is empty")
        op = self._undo[-1]
        self._revert(op)  # raises on failure, leaving both stacks untouched
        self._undo.pop()
        self._redo.append(op)
        self.stack_changed.emit()
        self.undone.emit(op.to_dict())
        return op

    def redo(self) -> FileOperation:
        if not self._redo:
            raise IndexError("redo stack is empty")
        op = self._redo[-1]
        self._apply(op)
        self._redo.pop()
        self._undo.append(op)
        self.stack_changed.emit()
        self.redone.emit(op.to_dict())
        return op

    # ------------------------------------------------------------ applicators

    def _revert(self, op: FileOperation):
        if op.kind in ("rename", "move"):
            _move_back(op.dest, op.src)
        elif op.kind == "trash":
            restore_from_trash(op.dest, op.src)
        else:  # pragma: no cover - defensive
            raise ValueError(f"unknown operation kind: {op.kind!r}")

    def _apply(self, op: FileOperation):
        if op.kind in ("rename", "move"):
            _move_back(op.src, op.dest)
        elif op.kind == "trash":
            new_dest = move_to_trash(op.src)
            if new_dest is None:
                raise RuntimeError(f"could not re-trash {op.src}")
            op.dest = new_dest  # keep later undos accurate after name dedupe
        else:  # pragma: no cover - defensive
            raise ValueError(f"unknown operation kind: {op.kind!r}")


def _move_back(src: str, dest: str):
    """Rename/move *src* to *dest*, refusing to clobber an existing target."""
    src = os.path.abspath(src)
    dest = os.path.abspath(dest)
    if not os.path.lexists(src):
        raise FileNotFoundError(src)
    if os.path.lexists(dest):
        raise FileExistsError(dest)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    try:
        os.rename(src, dest)
    except OSError:
        shutil.move(src, dest)
