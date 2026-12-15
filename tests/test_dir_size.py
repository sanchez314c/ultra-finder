"""Tests for core.dir_size (real recursive folder sizes) and view wiring.

Stdlib unittest + PyQt6 offscreen, per repo doctrine. Covers:
    - format_size formatting table
    - compute_dir_size: recursion, /proc //sys //dev skip, symlink loop safety,
      symlink targets never followed, permission errors, fifo/socket entries
    - DirSizeCache: (path, mtime_ns) keying, LRU eviction, clear
    - DirSizeManager: sync file sizes, async folder walk + size_ready signal,
      caching (single walk), mtime invalidation, cancel_pending, shutdown
    - View wiring: ListView Size column + numeric sort, IconView tooltip +
      delegate paint, MillerView tooltip + delegate paint + deleted-widget
      singleShot guard.

Run:  QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests/test_dir_size.py -v
"""

import atexit
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "src")

# Isolation MUST be set before any core module import (settings reads env at
# import time) and before Qt picks a platform.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_TEST_CFG = tempfile.mkdtemp(prefix="uf-dirsize-cfg-")
os.environ.setdefault("ULTRAFINDER_CONFIG_DIR", _TEST_CFG)

sys.path.insert(0, SRC)

from core import dir_size  # noqa: E402
from core.dir_size import (  # noqa: E402
    DirSizeCache,
    DirSizeManager,
    compute_dir_size,
    format_size,
)

_APP = None


def _app():
    """Return the process QApplication, keeping it alive for the whole module.

    A QApplication created and immediately dropped gets garbage-collected,
    destroying the C++ app and every QObject created afterwards — so the
    reference is held in a module global (same pattern as test_window_fix).
    """
    global _APP
    from PyQt6.QtWidgets import QApplication

    existing = QApplication.instance()
    if existing is not None:
        return existing
    if _APP is None:
        _APP = QApplication([])
    return _APP


def _wait_until(predicate, timeout_s: float = 15.0) -> bool:
    """Pump the Qt event loop until predicate() is true or timeout expires."""
    app = _app()
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _pump(seconds: float = 0.3) -> None:
    """Pump the Qt event loop for a fixed time (no predicate)."""
    _wait_until(lambda: False, seconds)


def _wait_proxy_rows(view, count: int, timeout_s: float = 15.0) -> bool:
    """Wait for a view's proxy to show `count` rows at its CURRENT root index.

    The root index is re-fetched every iteration: the async model resolves
    directories after construction, and repeatedly feeding a stale
    unresolvable index into QSortFilterProxyModel.rowCount can segfault.
    """
    def pred():
        ri = view.rootIndex()
        return ri.isValid() and view._proxy.rowCount(ri) == count

    return _wait_until(pred, timeout_s)


def _wait_column_rows(column, count: int, timeout_s: float = 15.0) -> bool:
    """Same as _wait_proxy_rows for a MillerColumn (model() is its proxy)."""
    def pred():
        ri = column.rootIndex()
        return ri.isValid() and column.model().rowCount(ri) == count

    return _wait_until(pred, timeout_s)


def _make_tree(root: str) -> dict:
    """Standard fixture tree, byte counts chosen to be exact and sortable.

    root/
        big.bin     -> 5000 B
        tiny.txt    -> 1 B
        sub/
            inner.txt -> 100 B
    Returns {name: path}.
    """
    paths = {}
    sub = os.path.join(root, "sub")
    os.makedirs(sub, exist_ok=True)
    for name, size in (("big.bin", 5000), ("tiny.txt", 1)):
        p = os.path.join(root, name)
        with open(p, "wb") as f:
            f.write(b"x" * size)
        paths[name] = p
    inner = os.path.join(sub, "inner.txt")
    with open(inner, "wb") as f:
        f.write(b"x" * 100)
    paths["sub"] = sub
    paths["inner"] = inner
    return paths


# ─────────────────────────────── format_size ───────────────────────────────


class FormatSizeTests(unittest.TestCase):
    def test_bytes(self):
        self.assertEqual(format_size(0), "0 B")
        self.assertEqual(format_size(1), "1 B")
        self.assertEqual(format_size(512), "512 B")
        self.assertEqual(format_size(1023), "1023 B")

    def test_units(self):
        self.assertEqual(format_size(1024), "1.0 KB")
        self.assertEqual(format_size(1536), "1.5 KB")
        self.assertEqual(format_size(1024**2), "1.0 MB")
        self.assertEqual(format_size(5 * 1024**2), "5.0 MB")
        self.assertEqual(format_size(1024**3), "1.0 GB")
        self.assertEqual(format_size(1024**4), "1.0 TB")

    def test_caps_at_tb(self):
        self.assertEqual(format_size(2 * 1024**4), "2.0 TB")
        self.assertEqual(format_size(10 * 1024**5), "10240.0 TB")

    def test_bad_input_clamps_to_zero(self):
        self.assertEqual(format_size(-5), "0 B")
        self.assertEqual(format_size(None), "0 B")
        self.assertEqual(format_size(float("nan")), "0 B")


# ───────────────────────────── compute_dir_size ─────────────────────────────


class ComputeDirSizeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="uf-ds-")
        self.root = self._tmp.name
        self.addCleanup(self._tmp.cleanup)
        self.paths = _make_tree(self.root)

    def test_recursive_sum_is_exact(self):
        # sub/inner.txt (100) + big.bin (5000) + tiny.txt (1); dirs and dir
        # entries themselves contribute nothing.
        self.assertEqual(compute_dir_size(self.root), 5101)

    def test_empty_dir_is_zero(self):
        empty = os.path.join(self.root, "empty")
        os.mkdir(empty)
        self.assertEqual(compute_dir_size(empty), 0)

    def test_skips_virtual_filesystems(self):
        self.assertEqual(compute_dir_size("/proc"), 0)
        self.assertEqual(compute_dir_size("/sys"), 0)
        self.assertEqual(compute_dir_size("/dev"), 0)
        self.assertTrue(dir_size._is_virtual_fs("/proc/self"))
        self.assertFalse(dir_size._is_virtual_fs(self.root))

    def test_symlink_loop_terminates(self):
        # a/loop -> a: must not follow, must terminate, must not explode.
        a = os.path.join(self.root, "loopdir")
        os.mkdir(a)
        with open(os.path.join(a, "f.txt"), "wb") as f:
            f.write(b"x" * 50)
        os.symlink(a, os.path.join(a, "loop"))
        result = compute_dir_size(a)  # would hang / RecursionError if it followed
        self.assertGreaterEqual(result, 50)
        self.assertLess(result, 1000)  # just the file + the link entry itself

    def test_symlink_to_outside_file_is_not_followed(self):
        link = os.path.join(self.root, "ext_link")
        os.symlink(self.paths["big.bin"], link)  # 5000 B target
        result = compute_dir_size(self.root)
        # link's own lstat size (path length), never the 5000 B target twice
        self.assertLess(result, 5101 + 5000)
        self.assertLess(result, 5101 + len(self.paths["big.bin"]) + 1)

    def test_permission_error_is_graceful(self):
        locked = os.path.join(self.root, "locked")
        os.mkdir(locked)
        with open(os.path.join(locked, "hidden.txt"), "wb") as f:
            f.write(b"x" * 4096)
        os.chmod(locked, 0o000)
        self.addCleanup(os.chmod, locked, 0o700)
        try:
            result = compute_dir_size(self.root)  # must not raise
            self.assertEqual(result, 5101)  # unreadable subtree contributes 0
            self.assertEqual(compute_dir_size(locked), 0)  # unreadable top dir
        finally:
            os.chmod(locked, 0o700)

    def test_fifo_and_socket_entries_are_ignored(self):
        fifo = os.path.join(self.root, "pipe")
        os.mkfifo(fifo)
        sock = os.path.join(self.root, "sock")
        import socket as _socket

        s = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM)
        try:
            s.bind(sock)
        finally:
            s.close()
        self.assertEqual(compute_dir_size(self.root), 5101)  # unchanged by specials


# ──────────────────────────────── DirSizeCache ────────────────────────────────


class DirSizeCacheTests(unittest.TestCase):
    def test_roundtrip_and_mtime_keying(self):
        cache = DirSizeCache(max_entries=10)
        cache.put("/a", 100, 5)
        self.assertEqual(cache.get("/a", 100), 5)
        self.assertIsNone(cache.get("/a", 200), "different mtime must miss")
        self.assertIsNone(cache.get("/b", 100), "different path must miss")

    def test_lru_eviction(self):
        cache = DirSizeCache(max_entries=2)
        cache.put("/a", 1, 10)
        cache.put("/b", 1, 20)
        cache.put("/c", 1, 30)  # evicts /a (oldest)
        self.assertEqual(len(cache), 2)
        self.assertIsNone(cache.get("/a", 1))
        self.assertEqual(cache.get("/b", 1), 20)
        self.assertEqual(cache.get("/c", 1), 30)

    def test_get_refreshes_lru_order(self):
        cache = DirSizeCache(max_entries=2)
        cache.put("/a", 1, 10)
        cache.put("/b", 1, 20)
        cache.get("/a", 1)  # touch: /a becomes newest
        cache.put("/c", 1, 30)  # evicts /b now
        self.assertEqual(cache.get("/a", 1), 10)
        self.assertIsNone(cache.get("/b", 1))

    def test_clear(self):
        cache = DirSizeCache(max_entries=5)
        cache.put("/a", 1, 10)
        cache.clear()
        self.assertEqual(len(cache), 0)


# ─────────────────────────────── DirSizeManager ───────────────────────────────


class DirSizeManagerTests(unittest.TestCase):
    def setUp(self):
        _app()  # QApplication for QObject/signal delivery
        self._tmp = tempfile.TemporaryDirectory(prefix="uf-ds-mgr-")
        self.root = self._tmp.name
        self.addCleanup(self._tmp.cleanup)
        self.paths = _make_tree(self.root)
        self.manager = DirSizeManager(max_workers=2)
        self.addCleanup(self.manager.shutdown, True)

    def test_file_size_returns_synchronously(self):
        self.assertEqual(self.manager.request_size(self.paths["big.bin"]), 5000)
        self.assertEqual(self.manager.peek_size(self.paths["tiny.txt"]), 1)

    def test_folder_async_walk_emits_size_ready_once(self):
        got = []
        self.manager.size_ready.connect(lambda p, s: got.append((p, s)))
        self.assertIsNone(self.manager.request_size(self.paths["sub"]))
        self.assertTrue(_wait_until(lambda: got))
        self.assertEqual(got, [(self.paths["sub"], 100)])
        # Completed: same request now returns synchronously, no second emission
        self.assertEqual(self.manager.request_size(self.paths["sub"]), 100)
        _pump(0.2)
        self.assertEqual(len(got), 1)

    def test_walk_computed_once_then_cached(self):
        real = dir_size.compute_dir_size
        calls = []
        with mock.patch("core.dir_size.compute_dir_size", side_effect=lambda p, c=None: (calls.append(p), real(p, c))[1]):
            self.assertIsNone(self.manager.request_size(self.root))
            self.assertTrue(_wait_until(lambda: self.manager.request_size(self.root) == 5101))
            _pump(0.2)
            self.assertEqual(calls, [self.root], "one folder must be walked exactly once")

    def test_content_change_invalidates_cache_via_mtime(self):
        sub = self.paths["sub"]
        self.assertTrue(_wait_until(lambda: self.manager.request_size(sub) == 100))
        with open(os.path.join(sub, "more.txt"), "wb") as f:
            f.write(b"y" * 60)  # bumps the directory mtime
        self.assertTrue(_wait_until(lambda: self.manager.request_size(sub) == 160))

    def test_cancel_pending_drops_result_then_recovers(self):
        started = threading.Event()
        release = threading.Event()

        def slow(path, cancel_event=None):
            started.set()
            release.wait(timeout=10)
            if cancel_event is not None and cancel_event.is_set():
                raise dir_size._SizeCancelled
            return 123

        got = []
        self.manager.size_ready.connect(lambda p, s: got.append((p, s)))
        with mock.patch("core.dir_size.compute_dir_size", side_effect=slow):
            self.assertIsNone(self.manager.request_size(self.root))
            self.assertTrue(started.wait(timeout=10))
            self.manager.cancel_pending()
            release.set()
            _wait_until(lambda: False, 0.3)  # pump: job finishes, result must be dropped
            self.assertNotIn((self.root, 123), got)
            self.assertEqual(self.manager._pending, {})
            # Fresh generation: a new request completes normally
            self.assertTrue(_wait_until(lambda: self.manager.request_size(self.root) == 123))
            self.assertIn((self.root, 123), got)

    def test_virtual_fs_returns_zero_without_walk(self):
        got = []
        self.manager.size_ready.connect(lambda p, s: got.append((p, s)))
        self.assertTrue(_wait_until(lambda: self.manager.request_size("/proc") == 0))
        self.assertIn(("/proc", 0), got)

    def test_shutdown_blocks_new_requests(self):
        m = DirSizeManager(max_workers=1)
        m.shutdown(wait=True)
        self.assertIsNone(m.request_size(self.paths["tiny.txt"]))

    def test_missing_path_returns_none(self):
        self.assertIsNone(self.manager.request_size("/nonexistent/definitely/gone"))
        self.assertIsNone(self.manager.peek_size("/nonexistent/definitely/gone"))


# ─────────────────────────── view wiring (offscreen Qt) ───────────────────────────


class ViewWiringTests(unittest.TestCase):
    """ListView / IconView / MillerView against a real temp tree, offscreen.

    Fixtures live under /tmp: FoldersFirstProxy hides dot-named entries, so a
    tree under a dot-prefixed ancestor directory would be
    unreachable through the proxy and the views could never display it.
    """

    @classmethod
    def setUpClass(cls):
        _app()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="uf-ds-view-", dir="/tmp")
        self.root = self._tmp.name
        self.addCleanup(self._tmp.cleanup)
        self.paths = _make_tree(self.root)

    def _rows(self, proxy, root_index):

        rows = []
        model = proxy.sourceModel()
        for row in range(proxy.rowCount(root_index)):
            idx = proxy.index(row, 0, root_index)
            path = model.filePath(proxy.mapToSource(idx))
            rows.append((row, path))
        return rows

    def test_list_view_size_column_real_folder_size(self):
        from PyQt6.QtCore import Qt

        from widgets.list_view import ListView

        view = ListView(initial_path=self.root)
        self.addCleanup(view.deleteLater)
        src_root = view._fs_model.index(self.root)
        # Wait for the async directory listing, THEN for the re-anchored proxy root
        self.assertTrue(_wait_until(lambda: view._fs_model.rowCount(src_root) == 3))
        self.assertTrue(_wait_proxy_rows(view, 3))

        sub = view._fs_model.index(self.paths["sub"])
        col1 = sub.siblingAtColumn(1)
        self.assertTrue(
            _wait_until(lambda: view._fs_model.data(col1, Qt.ItemDataRole.DisplayRole) not in ("...", "", None)),
            "folder size never resolved from '...'",
        )
        self.assertEqual(view._fs_model.data(col1, Qt.ItemDataRole.DisplayRole), "100 B")
        self.assertEqual(view._fs_model.data(sub, Qt.ItemDataRole.DisplayRole), "sub")

        big = view._fs_model.index(self.paths["big.bin"])
        self.assertEqual(view._fs_model.data(big.siblingAtColumn(1), Qt.ItemDataRole.DisplayRole), "4.9 KB")
        self.assertEqual(view._fs_model.data(big, Qt.ItemDataRole.DisplayRole), "big.bin")

    def test_list_view_size_sort_is_numeric_for_files_and_folders(self):
        from PyQt6.QtCore import Qt

        from widgets.list_view import ListView

        view = ListView(initial_path=self.root)
        self.addCleanup(view.deleteLater)
        src_root = view._fs_model.index(self.root)
        self.assertTrue(_wait_until(lambda: view._fs_model.rowCount(src_root) == 3))
        self.assertTrue(_wait_proxy_rows(view, 3))
        root_index = view.rootIndex()
        # Ensure the folder size is known before sorting so the assertion is deterministic
        from core.dir_size import get_dir_size_manager

        self.assertTrue(_wait_until(lambda: get_dir_size_manager().request_size(self.paths["sub"]) == 100))

        view.set_folders_on_top(True)
        view._proxy.sort(1, Qt.SortOrder.AscendingOrder)
        self.assertTrue(_wait_until(lambda: True, 0.2))
        rows = self._rows(view._proxy, root_index)
        ordered = [os.path.basename(p) for _, p in rows]
        # Folder first (100 B), then files by byte size ascending: tiny.txt (1) < big.bin (5000)
        self.assertEqual(ordered, ["sub", "tiny.txt", "big.bin"], f"size sort wrong: {rows}")

    def test_icon_view_tooltip_carries_real_sizes_and_delegate_paints(self):
        from PyQt6.QtCore import QRect, Qt
        from PyQt6.QtGui import QPainter, QPixmap
        from PyQt6.QtWidgets import QStyleOptionViewItem

        from widgets.icon_view import IconView

        view = IconView(initial_path=self.root)
        self.addCleanup(view.deleteLater)
        src_root = view._fs_model.index(self.root)
        self.assertTrue(_wait_until(lambda: view._fs_model.rowCount(src_root) == 3))
        self.assertTrue(_wait_proxy_rows(view, 3))

        sub = view._fs_model.index(self.paths["sub"])
        # First hover schedules the walk; tooltip starts as "..."
        first = str(view._fs_model.data(sub, Qt.ItemDataRole.ToolTipRole))
        self.assertIn("Folder", first)
        self.assertTrue(
            _wait_until(lambda: "100 B" in str(view._fs_model.data(sub, Qt.ItemDataRole.ToolTipRole))),
            "folder tooltip never updated with the real size",
        )
        big = view._fs_model.index(self.paths["big.bin"])
        self.assertIn("4.9 KB", str(view._fs_model.data(big, Qt.ItemDataRole.ToolTipRole)))

        # Delegate paint smoke test: icon mode with the size subtitle line
        pixmap = QPixmap(100, 112)
        painter = QPainter(pixmap)
        try:
            opt = QStyleOptionViewItem()
            opt.initFrom(view)
            opt.rect = QRect(0, 0, 100, 112)
            opt.decorationPosition = QStyleOptionViewItem.Position.Top
            opt.font = view.font()
            opt.icon = view._fs_model.data(sub, Qt.ItemDataRole.DecorationRole)
            proxy_idx = view._proxy.mapFromSource(sub)
            view._thumb_delegate.paint(painter, opt, proxy_idx)
        finally:
            painter.end()

    def test_miller_view_rows_and_delegate_paint(self):
        from PyQt6.QtCore import QRect, Qt
        from PyQt6.QtGui import QPainter, QPixmap
        from PyQt6.QtWidgets import QStyleOptionViewItem

        from widgets.miller_view import MillerView

        view = MillerView(initial_path=self.root)
        self.addCleanup(view.deleteLater)
        # __init__ builds exactly one column for the initial path
        self.assertTrue(_wait_until(lambda: len(view._columns) == 1))
        col = view._columns[-1]
        col_root_src = col._fs_model.index(col.get_path())
        self.assertTrue(_wait_until(lambda: col._fs_model.rowCount(col_root_src) == 3))
        self.assertTrue(_wait_column_rows(col, 3))

        sub = col._fs_model.index(self.paths["sub"])
        first = str(col._fs_model.data(sub, Qt.ItemDataRole.ToolTipRole))
        self.assertIn("Folder", first)
        self.assertTrue(
            _wait_until(lambda: "100 B" in str(col._fs_model.data(sub, Qt.ItemDataRole.ToolTipRole)))
        )

        # Delegate paint smoke test at a width above MIN_WIDTH_FOR_SIZE
        pixmap = QPixmap(240, 24)
        painter = QPainter(pixmap)
        try:
            opt = QStyleOptionViewItem()
            opt.initFrom(col)
            opt.rect = QRect(0, 0, 240, 24)
            opt.font = col.font()
            opt.icon = col._fs_model.data(sub, Qt.ItemDataRole.DecorationRole)
            proxy_idx = col._proxy.mapFromSource(sub)
            col._ghost_delegate.paint(painter, opt, proxy_idx)
        finally:
            painter.end()

    def test_miller_view_guarded_timers_noop_after_widget_deleted(self):
        from PyQt6 import sip
        from PyQt6.QtCore import QEventLoop, QTimer

        from widgets.miller_view import MillerView

        view = MillerView(initial_path=self.root)
        _app().processEvents()
        view.setParent(None)
        view.deleteLater()
        # A real event loop is required for DeferredDelete to be processed
        loop = QEventLoop()
        QTimer.singleShot(300, loop.quit)
        loop.exec()
        self.assertTrue(sip.isdeleted(view), "deleteLater must have been processed")
        # The guarded 200/300 ms singleShots fire here on the dead widget —
        # if the guard regresses, this pump crashes / raises on the dead C++ object
        _wait_until(lambda: False, 0.5)


if __name__ == "__main__":
    unittest.main()
else:
    # When run via unittest's CLI, register a clean shutdown so the process
    # exits promptly instead of lingering on executor/Qt threads at teardown.
    def _shutdown_at_exit():
        try:
            manager = dir_size.get_dir_size_manager()
            manager.cancel_pending()
            manager.shutdown(wait=True)
        except Exception:
            pass
        try:
            app = _app()
            if app is not None:
                app.processEvents()
        except Exception:
            pass

    atexit.register(_shutdown_at_exit)
