"""Sequential copy/move queue — rsync-powered Smart Copy with shutil fallback.

Uses rsync for all copy operations when available:
- Delta transfer (only changed bytes on re-copy)
- Progress reporting with per-file granularity
- Resume interrupted transfers (--partial)
- Preserves permissions, timestamps, symlinks
Falls back to shutil if rsync is not installed.
"""

import os
import re
import shutil
import subprocess
from dataclasses import dataclass

from PyQt6.QtCore import QObject, QThread, pyqtSignal


def _rsync_available() -> bool:
    """Check if rsync is installed."""
    try:
        result = subprocess.run(["rsync", "--version"], capture_output=True, timeout=5)
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


# Module-level check (once)
RSYNC_AVAILABLE = _rsync_available()


@dataclass
class FileOperation:
    """A single copy or move operation in the queue."""

    sources: list[str]
    destination: str
    mode: str  # "copy" or "cut"
    total_bytes: int = 0
    transferred_bytes: int = 0


class CopyWorker(QThread):
    """Worker thread that processes file operations sequentially.

    Uses rsync for copies (delta transfer, progress, resume).
    Falls back to shutil if rsync is unavailable.
    Move operations: rsync copy + delete source (cross-device),
    or shutil.move (same device).
    """

    progress = pyqtSignal(int, int, str)  # transferred, total, current_file
    operation_started = pyqtSignal(str)  # description
    operation_complete = pyqtSignal()
    operation_error = pyqtSignal(str, str)  # file, error message
    queue_empty = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue: list[FileOperation] = []
        self._running = True
        self._cancel_current = False
        self._current_process: subprocess.Popen | None = None

    def enqueue(self, sources: list[str], destination: str, mode: str):
        """Add an operation to the queue."""
        op = FileOperation(sources=sources, destination=destination, mode=mode)
        for src in sources:
            if os.path.isfile(src):
                try:
                    op.total_bytes += os.path.getsize(src)
                except OSError:
                    pass
            elif os.path.isdir(src):
                for root, dirs, files in os.walk(src):
                    for f in files:
                        try:
                            op.total_bytes += os.path.getsize(os.path.join(root, f))
                        except OSError:
                            pass
        self._queue.append(op)
        if not self.isRunning():
            self.start()

    def cancel_current(self):
        self._cancel_current = True
        if self._current_process:
            try:
                self._current_process.terminate()
            except OSError:
                pass

    def stop(self):
        """Clean shutdown: cancel the current op, kill its subprocess, wait.

        Bounded to 2s so closing the app mid-copy never hangs the GUI; if
        the worker is somehow still running after that (uninterruptible
        shutil chunk), hard-terminate the thread so the QThread object is
        never destroyed while its thread is alive — that aborts Qt.
        """
        self._running = False
        self._cancel_current = True
        if self._current_process:
            try:
                self._current_process.terminate()
            except OSError:
                pass
        if not self.wait(2000):
            self.terminate()
            self.wait(2000)

    def run(self):
        while self._running:
            if not self._queue:
                self.queue_empty.emit()
                return

            op = self._queue.pop(0)
            self._cancel_current = False

            action = "Moving" if op.mode == "cut" else "Copying"
            method = " (rsync)" if RSYNC_AVAILABLE else ""
            desc = f"{action} {len(op.sources)} item(s){method}"
            self.operation_started.emit(desc)

            for src in op.sources:
                if self._cancel_current:
                    break

                basename = os.path.basename(src)
                dest_path = os.path.join(op.destination, basename)
                dest_path = self._resolve_collision(dest_path)

                try:
                    self.progress.emit(op.transferred_bytes, op.total_bytes, basename)

                    if op.mode == "cut":
                        self._do_move(src, dest_path, op)
                    else:
                        self._do_copy(src, dest_path, op)

                    self.progress.emit(op.transferred_bytes, op.total_bytes, basename)

                except Exception as e:
                    self.operation_error.emit(src, str(e))

            self.operation_complete.emit()

    def _do_copy(self, src: str, dest: str, op: FileOperation):
        """Copy using rsync if available, shutil fallback."""
        if RSYNC_AVAILABLE:
            self._rsync_copy(src, dest, op)
        else:
            self._shutil_copy(src, dest, op)

    def _do_move(self, src: str, dest: str, op: FileOperation):
        """Move: try os.rename first (instant same-device), then rsync+delete, then shutil."""
        try:
            # Same-device rename is instant
            os.rename(src, dest)
            if os.path.isfile(dest):
                try:
                    op.transferred_bytes += os.path.getsize(dest)
                except OSError:
                    pass
            return
        except OSError:
            pass  # Cross-device — need copy + delete

        # Cross-device move: copy then delete source
        if RSYNC_AVAILABLE:
            self._rsync_copy(src, dest, op)
        else:
            self._shutil_copy(src, dest, op)

        # Delete source only after an uncancelled copy — a cancelled copy
        # may be partial, and deleting the source would lose data.
        if not self._cancel_current and os.path.exists(dest):
            if os.path.isdir(src):
                shutil.rmtree(src)
            else:
                os.remove(src)

    def _rsync_copy(self, src: str, dest: str, op: FileOperation):
        """Copy using rsync with progress parsing.

        rsync flags:
          -a          archive mode (preserves permissions, timestamps, symlinks)
          --partial   keep partially transferred files (resume support)
          --info=progress2  show overall transfer progress
          -h          human-readable sizes
        """
        # For directories, rsync wants trailing slash on source to copy contents
        rsync_src = src
        if os.path.isdir(src):
            rsync_src = src.rstrip("/") + "/"
            os.makedirs(dest, exist_ok=True)

        cmd = [
            "rsync",
            "-a",
            "--partial",
            "--info=progress2",
            "-h",
            rsync_src,
            dest if os.path.isdir(src) else os.path.dirname(dest) + "/",
        ]

        # For single file copies, ensure dest filename is preserved
        if os.path.isfile(src):
            cmd = [
                "rsync",
                "-a",
                "--partial",
                "--info=progress2",
                "-h",
                rsync_src,
                dest,
            ]

        self._current_process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        basename = os.path.basename(src)

        # Parse rsync --info=progress2 output
        # Format: "1,234,567  45%  12.34MB/s  0:00:03"
        progress_re = re.compile(r"([\d,]+)\s+(\d+)%")

        for line in self._current_process.stdout:
            if self._cancel_current:
                self._current_process.terminate()
                self._current_process.wait()
                self._current_process = None
                return

            line = line.strip()
            match = progress_re.search(line)
            if match:
                pct = int(match.group(2))
                # Estimate bytes from percentage of this item's size
                src_size = self._get_size(src)
                item_transferred = int(src_size * pct / 100)
                self.progress.emit(op.transferred_bytes + item_transferred, op.total_bytes, basename)

        self._current_process.wait()
        self._current_process = None

        # Update total transferred
        src_size = self._get_size(src)
        op.transferred_bytes += src_size

    def _shutil_copy(self, src: str, dest: str, op: FileOperation):
        """Fallback copy using shutil, checking cancellation between chunks
        so stop()/cancel_current() take effect promptly on large files."""
        basename = os.path.basename(src)
        if os.path.isdir(src):
            shutil.copytree(src, dest)
        else:
            self._copy_file_cancellable(src, dest)

        src_size = self._get_size(src)
        op.transferred_bytes += src_size
        self.progress.emit(op.transferred_bytes, op.total_bytes, basename)

    def _copy_file_cancellable(self, src: str, dest: str):
        """Copy a single file in 1MB chunks; on cancel, stop in place.

        The partial destination is left behind, mirroring rsync --partial
        (resume support). Cancel state is checked every chunk, so a
        shutdown wait(2000) never stalls on a multi-GB file.
        """
        chunk_size = 1 << 20
        with open(src, "rb") as fsrc, open(dest, "wb") as fdst:
            while True:
                if self._cancel_current:
                    return
                chunk = fsrc.read(chunk_size)
                if not chunk:
                    break
                fdst.write(chunk)

    @staticmethod
    def _get_size(path: str) -> int:
        """Get total size of a file or directory."""
        if os.path.isfile(path):
            try:
                return os.path.getsize(path)
            except OSError:
                return 0
        total = 0
        for root, dirs, files in os.walk(path):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
        return total

    @staticmethod
    def _resolve_collision(path: str) -> str:
        """Generate a unique filename if target already exists."""
        if not os.path.exists(path):
            return path
        base, ext = os.path.splitext(path)
        max_attempts = 10000
        for counter in range(1, max_attempts + 1):
            new_path = f"{base} ({counter}){ext}"
            if not os.path.exists(new_path):
                return new_path
        raise OSError(f"Could not find unique filename after {max_attempts} attempts: {path}")


class CopyQueue(QObject):
    """Manages the sequential copy/move queue with progress reporting.

    Automatically uses rsync when available for delta transfers,
    resume support, and progress reporting.
    """

    progress = pyqtSignal(int, int, str)
    operation_started = pyqtSignal(str)
    operation_complete = pyqtSignal()
    operation_error = pyqtSignal(str, str)
    queue_empty = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._worker = CopyWorker()
        self._worker.progress.connect(self.progress.emit)
        self._worker.operation_started.connect(self.operation_started.emit)
        self._worker.operation_complete.connect(self.operation_complete.emit)
        self._worker.operation_error.connect(self.operation_error.emit)
        self._worker.queue_empty.connect(self.queue_empty.emit)

    @property
    def uses_rsync(self) -> bool:
        return RSYNC_AVAILABLE

    def enqueue(self, sources: list[str], destination: str, mode: str):
        """Add a copy/move operation to the queue."""
        self._worker.enqueue(sources, destination, mode)

    def cancel_current(self):
        self._worker.cancel_current()

    def shutdown(self):
        self._worker.stop()
