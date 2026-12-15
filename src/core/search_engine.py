"""Recursive filename and content search with a cancellable QThread worker.

Backends:
- filename search: ``fd`` when installed, otherwise a pure-Python ``os.walk`` scan
- content search:  ``rg`` when installed, otherwise a pure-Python line scanner

Subprocesses are always spawned with argument lists (never ``shell=True``) and the
worker honours :meth:`cancel` between results, so searches stop promptly.

Signals:
- ``result_found(dict)`` — one dict per match
  (keys: path, name, is_dir, size, matched_line, matched_line_no)
- ``search_finished(int)`` — total results emitted; always emitted, even on cancel/error
- ``search_error(str)`` — human-readable backend failure description
"""

from __future__ import annotations

import contextlib
import fnmatch
import json
import os
import re
import shutil
import stat
import subprocess

from PyQt6.QtCore import QThread, pyqtSignal

#: Files larger than this are skipped by the pure-Python content scanner.
CONTENT_SIZE_LIMIT = 2_000_000
#: Emitted matched lines are truncated to this many characters.
MAX_LINE_CHARS = 500

_VALID_BACKENDS = (None, "python", "fd", "rg")
#: rg exits 1 for "no matches", which is a valid empty result, not an error.
RG_OK = frozenset({0, 1})


def fd_binary() -> str | None:
    """Return the ``fd`` binary path, or None when not installed."""
    return shutil.which("fd") or shutil.which("fdfind")


def rg_binary() -> str | None:
    """Return the ``rg`` binary path, or None when not installed."""
    return shutil.which("rg")


class SearchWorker(QThread):
    """Cancellable recursive search. One instance runs one search."""

    result_found = pyqtSignal(dict)
    search_finished = pyqtSignal(int)
    search_error = pyqtSignal(str)

    def __init__(
        self,
        root: str,
        filename_pattern: str = "",
        content_pattern: str = "",
        *,
        case_sensitive: bool = False,
        use_regex: bool = False,
        include_hidden: bool = True,
        respect_gitignore: bool = False,
        max_results: int = 10_000,
        backend: str | None = None,
        parent=None,
    ):
        super().__init__(parent)
        if backend not in _VALID_BACKENDS:
            raise ValueError(f"backend must be one of {None, 'python', 'fd', 'rg'}, got {backend!r}")
        root = os.path.abspath(root)
        if not os.path.isdir(root):
            raise ValueError(f"search root is not a directory: {root}")
        self.root = root
        self.filename_pattern = filename_pattern
        self.content_pattern = content_pattern
        self.case_sensitive = case_sensitive
        self.use_regex = use_regex
        self.include_hidden = include_hidden
        self.respect_gitignore = respect_gitignore
        self.max_results = max_results
        self.backend = backend
        self._cancelled = False
        self._count = 0
        # Compile early so an invalid regex fails at construction, not mid-search.
        if content_pattern and use_regex:
            flags = 0 if case_sensitive else re.IGNORECASE
            self._content_re = re.compile(content_pattern, flags)
        else:
            self._content_re = None

    # ------------------------------------------------------------------ API

    def cancel(self):
        """Ask the worker to stop at the next check (usually within one file)."""
        self._cancelled = True

    @property
    def is_cancelled(self) -> bool:
        return self._cancelled

    # ----------------------------------------------------------------- QThread

    def run(self):
        try:
            if self.content_pattern:
                self._content_search()
            else:
                self._name_search()
        except Exception as exc:  # report to the UI thread, never crash silently
            if not self._cancelled:
                self.search_error.emit(f"{type(exc).__name__}: {exc}")
        finally:
            self.search_finished.emit(self._count)

    # --------------------------------------------------------------- matching

    def _name_matches(self, name: str) -> bool:
        if not self.filename_pattern:
            return True
        pattern = self.filename_pattern
        if not self.case_sensitive:
            pattern = pattern.lower()
            name = name.lower()
        return fnmatch.fnmatchcase(name, pattern)

    def _line_matches(self, line: str) -> bool:
        if self._content_re is not None:
            return self._content_re.search(line) is not None
        needle = self.content_pattern
        haystack = line
        if not self.case_sensitive:
            needle = needle.lower()
            haystack = haystack.lower()
        return needle in haystack

    def _emit(
        self,
        path: str,
        *,
        is_dir: bool | None = None,
        matched_line: str | None = None,
        matched_line_no: int | None = None,
    ) -> bool:
        """Emit one result. Returns False when the caller should stop (cap reached)."""
        if self._count >= self.max_results:
            return False
        size = 0
        if is_dir is None:
            try:
                st = os.stat(path)
                is_dir = stat.S_ISDIR(st.st_mode)
                size = 0 if is_dir else st.st_size
            except OSError:
                is_dir = False
        if matched_line:
            matched_line = matched_line[:MAX_LINE_CHARS]
        self._count += 1
        self.result_found.emit(
            {
                "path": path,
                "name": os.path.basename(path.rstrip(os.sep)) or path,
                "is_dir": bool(is_dir),
                "size": size,
                "matched_line": matched_line,
                "matched_line_no": matched_line_no,
            }
        )
        return True

    # ------------------------------------------------------------ subprocesses

    def _iter_chunks(self, cmd: list[str], separator: bytes, ok_returncodes: frozenset[int] = frozenset({0})):
        """Yield separator-delimited chunks from a subprocess stdout stream."""
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        stdout = proc.stdout
        assert stdout is not None  # guaranteed by stdout=PIPE
        fileno = stdout.fileno()
        try:
            buf = b""
            while True:
                chunk = os.read(fileno, 65536)
                if not chunk:
                    break
                buf += chunk
                *parts, buf = buf.split(separator)
                for part in parts:
                    yield part
            if buf:
                yield buf
            returncode = proc.wait()
            if returncode not in ok_returncodes and not self._cancelled:
                raise RuntimeError(f"{cmd[0]} exited with status {returncode}")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    with contextlib.suppress(subprocess.TimeoutExpired):
                        proc.wait(timeout=2)
            with contextlib.suppress(Exception):
                stdout.close()  # avoid ResourceWarning on early generator exit

    def _stream_nul_paths(self, cmd: list[str]):
        for raw in self._iter_chunks(cmd, b"\0"):
            if self._cancelled:
                return
            path = os.fsdecode(raw)
            if path:
                yield path

    # ----------------------------------------------------------- name search

    def _name_search(self) -> None:
        if self.backend == "python":
            self._name_search_walk()
        elif self.backend == "rg":
            if rg_binary() is not None:
                self._name_search_rg()
            else:
                self._name_search_walk()
        elif fd_binary() is not None:  # backend None (auto) or "fd"
            self._name_search_fd()
        else:
            self._name_search_walk()

    def _name_search_fd(self) -> None:
        binary = fd_binary()
        if binary is None:
            self._name_search_walk()
            return
        cmd = [binary]
        if self.include_hidden:
            cmd.append("--hidden")
        if not self.respect_gitignore:
            cmd.append("--no-ignore")
        if not self.case_sensitive:
            cmd.append("--ignore-case")
        cmd += ["--absolute-path", "--print0"]
        if self.filename_pattern:
            cmd += ["--glob", self.filename_pattern]
        cmd.append(self.root)
        for path in self._stream_nul_paths(cmd):
            if self._cancelled:
                return
            if self._name_matches(os.path.basename(path)):
                if not self._emit(path):
                    return

    def _name_search_rg(self) -> None:
        binary = rg_binary()
        if binary is None:
            self._name_search_walk()
            return
        cmd = [binary]
        if self.include_hidden:
            cmd.append("--hidden")
        if not self.respect_gitignore:
            cmd.append("--no-ignore")
        cmd += ["--files", "--", self.root]
        for raw in self._iter_chunks(cmd, b"\n", RG_OK):
            if self._cancelled:
                return
            path = os.fsdecode(raw)
            if path and self._name_matches(os.path.basename(path)):
                if not self._emit(path, is_dir=False):
                    return

    def _name_search_walk(self) -> None:
        for dirpath, dirs, files in os.walk(self.root, followlinks=False):
            if self._cancelled:
                return
            dirs.sort()
            files.sort()
            for name in dirs:
                if self._name_matches(name):
                    if not self._emit(os.path.join(dirpath, name), is_dir=True):
                        return
            if self._cancelled:
                return
            for name in files:
                if self._name_matches(name):
                    if not self._emit(os.path.join(dirpath, name), is_dir=False):
                        return

    # --------------------------------------------------------- content search

    def _content_search(self) -> None:
        if self.backend == "python" or rg_binary() is None:
            self._content_scan()
        else:
            self._content_search_rg()

    def _content_search_rg(self) -> None:
        binary = rg_binary()
        if binary is None:
            self._content_scan()
            return
        cmd = [binary]
        if self.include_hidden:
            cmd.append("--hidden")
        if not self.respect_gitignore:
            cmd.append("--no-ignore")
        if not self.case_sensitive:
            cmd.append("--ignore-case")
        if not self.use_regex:
            cmd.append("--fixed-strings")
        cmd += ["--json", "-e", self.content_pattern, "--", self.root]
        for raw in self._iter_chunks(cmd, b"\n", RG_OK):
            if self._cancelled:
                return
            try:
                event = json.loads(raw.decode("utf-8", "replace"))
            except json.JSONDecodeError:
                continue
            if event.get("type") != "match":
                continue
            data = event.get("data") or {}
            path = _text_field(data.get("path"))
            if not path:
                continue
            if not self._name_matches(os.path.basename(path)):
                continue
            text = _text_field(data.get("lines"))
            if isinstance(text, str):
                text = text.rstrip("\r\n")
            else:
                text = None
            if not self._emit(
                path,
                is_dir=False,
                matched_line=text,
                matched_line_no=data.get("line_number"),
            ):
                return

    def _content_scan(self) -> None:
        for dirpath, dirs, files in os.walk(self.root, followlinks=False):
            if self._cancelled:
                return
            dirs.sort()
            files.sort()
            for name in files:
                if self._cancelled:
                    return
                if self._name_matches(name) and not self._scan_file(os.path.join(dirpath, name)):
                    return

    def _scan_file(self, path: str) -> bool:
        """Scan one file for content matches. Returns False to stop the search."""
        try:
            if os.path.getsize(path) > CONTENT_SIZE_LIMIT:
                return True
            with open(path, "rb") as fh:
                if b"\0" in fh.read(8192):  # binary heuristic
                    return True
        except OSError:
            return True
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                for line_no, line in enumerate(fh, start=1):
                    if self._cancelled:
                        return False
                    if self._line_matches(line):
                        if not self._emit(
                            path,
                            is_dir=False,
                            matched_line=line.rstrip("\r\n"),
                            matched_line_no=line_no,
                        ):
                            return False
        except OSError:
            pass
        return True


def _text_field(obj) -> str | None:
    """Read a rg --json path/lines value that carries text or raw bytes."""
    if not isinstance(obj, dict):
        return None
    if obj.get("text") is not None:
        return obj["text"]
    if "bytes" in obj:
        return bytes(obj["bytes"]).decode("utf-8", "replace")
    return None
