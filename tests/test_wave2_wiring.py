"""Wave 2 wiring tests for widgets.preview_panel (offscreen stdlib unittest).

Covers the PreviewPanel upgrades:
    - Folder size preview: real recursive size via core.dir_size's
      DirSizeManager — live "..." -> value update when size_ready fires,
      synchronous cached sizes, stale-path guard when switching folders,
      and disconnect on clear().
    - Archive preview (.zip / .tar.gz): entry count row + inline listing via
      core.archive_ops.list_archive, truncation past ARCHIVE_PREVIEW_LIMIT,
      and graceful icon fallback for corrupt archives.
    - Image metadata preview: Pillow dimensions + basic EXIF (Camera / Date)
      rows, absence for PNGs without EXIF, corrupt-image fallback.

Run:  QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests/test_wave2_wiring.py -v
"""

import atexit
import io
import os
import sys
import tarfile
import tempfile
import threading
import time
import unittest
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "src")

# Isolation MUST be set before any core module import (settings reads env at
# import time) and before Qt picks a platform.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_TEST_CFG = tempfile.mkdtemp(prefix="uf-wave2-cfg-")
os.environ.setdefault("ULTRAFINDER_CONFIG_DIR", _TEST_CFG)

sys.path.insert(0, SRC)

from core.dir_size import get_dir_size_manager  # noqa: E402
from widgets.preview_panel import ARCHIVE_PREVIEW_LIMIT, PreviewPanel  # noqa: E402

_APP = None


def _app():
    """Return the process QApplication, keeping it alive for the whole module.

    A QApplication created and immediately dropped gets garbage-collected,
    destroying the C++ app and every QObject created afterwards — so the
    reference is held in a module global (same pattern as test_dir_size).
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


def _info_texts(panel) -> list:
    """All metadata-row texts (raw rich-text strings) in display order."""
    from PyQt6.QtWidgets import QLabel

    texts = []
    layout = panel.info_layout
    for i in range(layout.count()):
        item = layout.itemAt(i)
        widget = item.widget() if item is not None else None
        if isinstance(widget, QLabel):
            texts.append(widget.text())
    return texts


def _make_dir(path: str, files: dict) -> int:
    """Create *path* with {name: byte_size} files (subdirs via 'a/b' names).

    Returns the total recursive byte count (dirs contribute nothing).
    """
    total = 0
    for name, size in files.items():
        target = os.path.join(path, name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as f:
            f.write(b"x" * size)
        total += size
    return total


# ─────────────────────── archive contents preview ───────────────────────


class _FinishedHook:
    """Stand-in for a QThread signal: records connect() callbacks."""

    def __init__(self):
        self.callbacks = []

    def connect(self, cb):
        self.callbacks.append(cb)


class _WedgedWorkerStub:
    """SearchWorker stand-in whose thread never finishes within the wait."""

    def __init__(self):
        self.cancel_called = False
        self.finished = _FinishedHook()

    def cancel(self):
        self.cancel_called = True

    def wait(self, _ms):
        return False

    def disconnect(self):
        raise TypeError("no connections")


class SearchDialogWorkerParkTests(unittest.TestCase):
    """A wedged worker must be parked, never garbage-collected mid-run."""

    def test_stuck_worker_is_parked_and_reference_dropped(self):
        _app()
        from dialogs.search_dialog import _ABANDONED_WORKERS, SearchDialog

        dialog = SearchDialog()
        worker = _WedgedWorkerStub()
        dialog._worker = worker
        self.assertNotIn(worker, _ABANDONED_WORKERS)
        dialog._shutdown_worker()
        self.assertTrue(worker.cancel_called)
        self.assertEqual(len(worker.finished.callbacks), 1)
        self.assertIn(worker, _ABANDONED_WORKERS)
        self.assertIsNone(dialog._worker)
        # Cleanup so the parked stub does not leak into other tests.
        _ABANDONED_WORKERS.remove(worker)
        self.assertNotIn(worker, _ABANDONED_WORKERS)

    def test_next_search_starts_clean_after_park(self):
        _app()
        from dialogs.search_dialog import _ABANDONED_WORKERS, SearchDialog

        dialog = SearchDialog()
        worker = _WedgedWorkerStub()
        dialog._worker = worker
        dialog._shutdown_worker()
        # With _worker cleared, a shutdown called again must be a no-op that
        # does not touch the parked worker.
        dialog._shutdown_worker()
        self.assertEqual(worker.cancel_called, True)
        self.assertIn(worker, _ABANDONED_WORKERS)
        _ABANDONED_WORKERS.remove(worker)


class ArchivePreviewTests(unittest.TestCase):
    def setUp(self):
        _app()
        self._tmp = tempfile.TemporaryDirectory(prefix="uf-wave2-arc-")
        self.root = self._tmp.name
        self.addCleanup(self._tmp.cleanup)
        self.panel = PreviewPanel()
        self.addCleanup(self.panel.deleteLater)

    def _texts(self):
        return _info_texts(self.panel)

    def test_zip_shows_entry_count_and_inline_listing(self):
        zp = os.path.join(self.root, "bundle.zip")
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr("docs/", "")  # directory entry
            zf.writestr("docs/readme.txt", "hello")
            zf.writestr("data.bin", b"\x00" * 2048)
        self.panel.preview_path(zp)
        self.assertTrue(self.panel.isVisible())
        self.assertEqual(self.panel.name_label.text(), "bundle.zip")
        self.assertIn("<b>Type:</b> Archive (.zip)", self._texts())
        self.assertIn("<b>Entries:</b> 3", self._texts())
        listing = self.panel.thumbnail_label.text()
        self.assertIn("docs/", listing)
        self.assertIn("docs/readme.txt", listing)
        self.assertIn("data.bin", listing)
        self.assertIn("2048 B", listing)

    def test_zip_truncates_listing_at_limit(self):
        zp = os.path.join(self.root, "big.zip")
        with zipfile.ZipFile(zp, "w") as zf:
            for i in range(60):
                zf.writestr(f"file_{i:02d}.txt", b"abcde")  # fixed 5-byte payload
        self.panel.preview_path(zp)
        self.assertIn("<b>Entries:</b> 60", self._texts())
        listing = self.panel.thumbnail_label.text()
        lines = listing.split("\n")
        self.assertEqual(len(lines), ARCHIVE_PREVIEW_LIMIT + 1, f"listing should list 50 + 1 truncation line: {lines}")
        self.assertEqual(lines[0], "file_00.txt  (5 B)")
        self.assertEqual(lines[ARCHIVE_PREVIEW_LIMIT - 1], "file_49.txt  (5 B)")
        self.assertEqual(lines[ARCHIVE_PREVIEW_LIMIT], "… and 10 more")
        self.assertNotIn("file_50.txt", listing)

    def test_tar_gz_shows_entries(self):
        tp = os.path.join(self.root, "bundle.tar.gz")
        with tarfile.open(tp, "w:gz") as tf:
            info = tarfile.TarInfo("a.txt")
            info.size = 3
            tf.addfile(info, io.BytesIO(b"abc"))
            dir_info = tarfile.TarInfo("sub")
            dir_info.type = tarfile.DIRTYPE
            tf.addfile(dir_info)
        self.panel.preview_path(tp)
        self.assertIn("<b>Type:</b> Archive (.tar.gz)", self._texts())
        self.assertIn("<b>Entries:</b> 2", self._texts())
        listing = self.panel.thumbnail_label.text()
        self.assertIn("a.txt", listing)
        self.assertIn("sub/", listing)

    def test_corrupt_zip_falls_back_to_icon_without_entries_row(self):
        zp = os.path.join(self.root, "broken.zip")
        with open(zp, "wb") as f:
            f.write(b"this is definitely not a zip archive")
        self.panel.preview_path(zp)  # must not raise
        self.assertFalse(any("Entries:" in t for t in self._texts()))
        self.assertIn("<b>Type:</b> Archive (.zip)", self._texts())


# ───────────────────────── folder size preview ─────────────────────────


class FolderSizePreviewTests(unittest.TestCase):
    def setUp(self):
        _app()
        self._tmp = tempfile.TemporaryDirectory(prefix="uf-wave2-dir-")
        self.root = self._tmp.name
        self.addCleanup(self._tmp.cleanup)
        self.panel = PreviewPanel()
        self.addCleanup(self.panel.deleteLater)

    def _size_text(self):
        for text in _info_texts(self.panel):
            if text.startswith("<b>Size:</b>"):
                return text
        return None

    def test_folder_size_updates_live_when_size_ready_fires(self):
        from unittest import mock

        from core import dir_size

        sub = os.path.join(self.root, "slow")
        _make_dir(sub, {"f.bin": 200})
        started = threading.Event()
        release = threading.Event()
        real_walk = dir_size.compute_dir_size  # captured before patching

        def slow_walk(path, cancel_event=None):
            started.set()
            release.wait(timeout=10)
            return real_walk(path, cancel_event)  # NOT the patched attribute

        try:
            with mock.patch("core.dir_size.compute_dir_size", side_effect=slow_walk):
                self.panel.preview_path(sub)
                self.assertTrue(self.panel.isVisible())
                self.assertTrue(started.wait(timeout=10), "background walk never started")
                self.assertEqual(
                    self._size_text(),
                    "<b>Size:</b> ...",
                    "placeholder size row missing while the walk runs",
                )
                self.assertIn("<b>Contents:</b> 1 items", _info_texts(self.panel))
                release.set()
                self.assertTrue(
                    _wait_until(lambda: self._size_text() == "<b>Size:</b> 200 B"),
                    f"size row never updated via size_ready: {self._size_text()!r}",
                )
        finally:
            release.set()

    def test_cached_folder_size_shows_immediately(self):
        sub = os.path.join(self.root, "warm")
        _make_dir(sub, {"a.txt": 100})
        manager = get_dir_size_manager()
        self.assertTrue(_wait_until(lambda: manager.request_size(sub) == 100))
        self.panel.preview_path(sub)
        self.assertEqual(self._size_text(), "<b>Size:</b> 100 B")

    def test_recursive_size_sums_subdirectories(self):
        sub = os.path.join(self.root, "tree")
        _make_dir(sub, {"top.bin": 100, "nested/deep.bin": 50})
        manager = get_dir_size_manager()
        self.assertTrue(_wait_until(lambda: manager.request_size(sub) == 150))
        self.panel.preview_path(sub)
        self.assertTrue(_wait_until(lambda: self._size_text() == "<b>Size:</b> 150 B"))

    def test_switching_folders_shows_only_current_folder_size(self):
        alpha = os.path.join(self.root, "alpha")
        beta = os.path.join(self.root, "beta")
        _make_dir(alpha, {"x.bin": 100})
        _make_dir(beta, {"y.bin": 300})
        self.panel.preview_path(alpha)
        self.panel.preview_path(beta)  # stale alpha result must be ignored
        self.assertTrue(
            _wait_until(lambda: self._size_text() == "<b>Size:</b> 300 B"),
            f"size row never settled on beta's size: {self._size_text()!r}",
        )
        _pump(0.2)
        self.assertNotIn("100 B", self._size_text())
        self.assertEqual(self.panel.name_label.text(), "beta")

    def test_clear_disconnects_size_updates(self):
        sub = os.path.join(self.root, "gone")
        _make_dir(sub, {"z.bin": 75})
        self.panel.preview_path(sub)
        self.panel.clear()
        self.assertFalse(self.panel.isVisible())
        self.assertIsNone(self.panel._size_path)
        self.assertIsNone(self.panel._size_row)
        self.assertEqual(_info_texts(self.panel), [])
        # Wait for the pending walk to finish, then pump: the late size_ready
        # must not resurrect rows or touch the cleared panel.
        self.assertTrue(_wait_until(lambda: get_dir_size_manager().peek_size(sub) is not None))
        _pump(0.2)
        self.assertEqual(_info_texts(self.panel), [])


# ───────────────────────── image metadata preview ─────────────────────────


class ImageMetadataTests(unittest.TestCase):
    def setUp(self):
        _app()
        self._tmp = tempfile.TemporaryDirectory(prefix="uf-wave2-img-")
        self.root = self._tmp.name
        self.addCleanup(self._tmp.cleanup)
        self.panel = PreviewPanel()
        self.addCleanup(self.panel.deleteLater)

    def _texts(self):
        return _info_texts(self.panel)

    def test_jpeg_dimensions_and_exif_camera_date(self):
        from PIL import Image as PILImage

        ip = os.path.join(self.root, "photo.jpg")
        img = PILImage.new("RGB", (64, 48), (120, 40, 200))
        exif = PILImage.Exif()
        exif[0x010F] = "TestMake"  # Make
        exif[0x0110] = "TestModel"  # Model
        exif[0x0132] = "2026:12:13 10:20:30"  # DateTime
        img.save(ip, "JPEG", exif=exif)

        self.panel.preview_path(ip)
        self.assertFalse(self.panel.thumbnail_label.pixmap().isNull(), "image thumbnail should render")
        self.assertIn("<b>Type:</b> image/jpeg", self._texts())
        self.assertIn("<b>Dimensions:</b> 64 x 48", self._texts())
        self.assertIn("<b>Camera:</b> TestMake TestModel", self._texts())
        self.assertIn("<b>Date:</b> 2026:12:13 10:20:30", self._texts())

    def test_png_without_exif_has_dimensions_only(self):
        from PIL import Image as PILImage

        ip = os.path.join(self.root, "plain.png")
        PILImage.new("RGB", (32, 16), (10, 10, 10)).save(ip, "PNG")
        self.panel.preview_path(ip)
        self.assertIn("<b>Dimensions:</b> 32 x 16", self._texts())
        self.assertFalse(any(t.startswith("<b>Camera:</b>") for t in self._texts()))
        self.assertFalse(any(t.startswith("<b>Date:</b>") for t in self._texts()))

    def test_corrupt_image_falls_back_without_metadata_rows(self):
        ip = os.path.join(self.root, "broken.png")
        with open(ip, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"garbage")
        self.panel.preview_path(ip)  # must not raise
        self.assertFalse(any(t.startswith("<b>Dimensions:</b>") for t in self._texts()))
        self.assertIn("<b>Type:</b> image/png", self._texts())


if __name__ == "__main__":
    unittest.main()
else:
    # When run via unittest's CLI, register a clean shutdown so the process
    # exits promptly instead of lingering on executor/Qt threads at teardown.
    def _shutdown_at_exit():
        try:
            manager = get_dir_size_manager()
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
