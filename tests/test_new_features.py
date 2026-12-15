"""Tests for the new core feature modules: search_engine, trash_undo,
archive_ops and git_status.

Run with:
    QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests/test_new_features.py
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
import unittest.mock
import zipfile
from io import BytesIO

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
sys.path.insert(0, SRC)

from PyQt6.QtCore import QCoreApplication, Qt  # noqa: E402

from core import archive_ops, git_status, trash_undo  # noqa: E402
from core.search_engine import CONTENT_SIZE_LIMIT, SearchWorker, fd_binary, rg_binary  # noqa: E402
from core.trash_undo import UndoStack, move_to_trash, read_trash_info, restore_from_trash  # noqa: E402

_APP: QCoreApplication | None = None


def _ensure_qt_app() -> QCoreApplication:
    global _APP
    if _APP is None:
        _APP = QCoreApplication.instance() or QCoreApplication([])
    return _APP


def _run_worker(worker: SearchWorker):
    """Run a worker to completion, collecting signals via direct connections."""
    results: list[dict] = []
    errors: list[str] = []
    finished: list[int] = []
    worker.result_found.connect(results.append, Qt.ConnectionType.DirectConnection)
    worker.search_error.connect(errors.append, Qt.ConnectionType.DirectConnection)
    worker.search_finished.connect(finished.append, Qt.ConnectionType.DirectConnection)
    worker.start()
    worker.wait()
    return results, errors, finished


# ---------------------------------------------------------------- search_engine


class SearchEngineTests(unittest.TestCase):
    def setUp(self):
        _ensure_qt_app()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        os.makedirs(os.path.join(self.root, "sub", "deep"))
        os.makedirs(os.path.join(self.root, "empty_dir"))
        self.write("alpha.py", "def hello():\n    return 'world'\n")
        self.write("beta.txt", "hello there\nSECOND LINE\n")
        self.write("sub/gamma.py", "print('hello')\n")
        self.write("sub/deep/delta.md", "# hello doc\n")

    def write(self, rel: str, content: str) -> str:
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    def paths(self, results: list[dict]) -> set[str]:
        return {os.path.relpath(r["path"], self.root) for r in results}

    # ---------------------------------------------------------- filename search

    def test_filename_glob_fallback(self):
        worker = SearchWorker(self.root, filename_pattern="*.py", backend="python")
        results, errors, finished = _run_worker(worker)
        self.assertEqual(errors, [])
        self.assertEqual(self.paths(results), {"alpha.py", "sub/gamma.py"})
        self.assertEqual(finished, [len(results)])

    def test_filename_matches_directories(self):
        worker = SearchWorker(self.root, filename_pattern="empty_dir", backend="python")
        results, errors, _ = _run_worker(worker)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["is_dir"])

    def test_filename_case_sensitivity(self):
        insensitive = SearchWorker(self.root, filename_pattern="ALPHA*", backend="python")
        results, _, _ = _run_worker(insensitive)
        self.assertEqual(self.paths(results), {"alpha.py"})
        sensitive = SearchWorker(
            self.root, filename_pattern="ALPHA*", case_sensitive=True, backend="python"
        )
        results, _, _ = _run_worker(sensitive)
        self.assertEqual(results, [])

    def test_result_dict_shape(self):
        worker = SearchWorker(self.root, filename_pattern="*.py", backend="python")
        results, _, _ = _run_worker(worker)
        self.assertTrue(results)
        for result in results:
            self.assertEqual(
                set(result), {"path", "name", "is_dir", "size", "matched_line", "matched_line_no"}
            )
            self.assertTrue(os.path.isabs(result["path"]))
            self.assertIsNone(result["matched_line"])
            self.assertIsNone(result["matched_line_no"])
            self.assertGreaterEqual(result["size"], 0)

    # ---------------------------------------------------------- content search

    def test_content_substring_fallback(self):
        worker = SearchWorker(self.root, content_pattern="hello", backend="python")
        results, errors, finished = _run_worker(worker)
        self.assertEqual(errors, [])
        self.assertEqual(self.paths(results), {"alpha.py", "beta.txt", "sub/gamma.py", "sub/deep/delta.md"})
        self.assertEqual(finished, [4])
        by_file = {os.path.basename(r["path"]): r for r in results}
        self.assertEqual(by_file["alpha.py"]["matched_line"], "def hello():")
        self.assertEqual(by_file["alpha.py"]["matched_line_no"], 1)
        self.assertEqual(by_file["delta.md"]["matched_line"], "# hello doc")

    def test_content_case_sensitivity(self):
        insensitive = SearchWorker(self.root, content_pattern="HELLO", backend="python")
        results, _, _ = _run_worker(insensitive)
        self.assertEqual(len(results), 4)
        sensitive = SearchWorker(
            self.root, content_pattern="HELLO", case_sensitive=True, backend="python"
        )
        results, _, _ = _run_worker(sensitive)
        self.assertEqual(results, [])

    def test_content_regex_fallback(self):
        worker = SearchWorker(
            self.root, content_pattern=r"\breturn\b", use_regex=True, backend="python"
        )
        results, _, _ = _run_worker(worker)
        self.assertEqual(self.paths(results), {"alpha.py"})
        self.assertEqual(results[0]["matched_line_no"], 2)

    def test_literal_pattern_not_treated_as_regex(self):
        # gamma.py contains this text; as a regex it would be an unbalanced paren.
        worker = SearchWorker(self.root, content_pattern="print('hello'", backend="python")
        results, _, _ = _run_worker(worker)
        self.assertEqual(self.paths(results), {"sub/gamma.py"})
        worker = SearchWorker(self.root, content_pattern="(world)", backend="python")
        results, _, _ = _run_worker(worker)
        self.assertEqual(results, [])  # no file literally contains "(world)"

    def test_invalid_regex_raises_at_construction(self):
        with self.assertRaises(re.error):
            SearchWorker(self.root, content_pattern="unclosed(", use_regex=True, backend="python")

    def test_content_respects_filename_filter(self):
        worker = SearchWorker(
            self.root, filename_pattern="*.py", content_pattern="hello", backend="python"
        )
        results, _, _ = _run_worker(worker)
        self.assertEqual(self.paths(results), {"alpha.py", "sub/gamma.py"})

    def test_content_skips_binary_and_oversized_files(self):
        with open(os.path.join(self.root, "blob.bin"), "wb") as fh:
            fh.write(b"hello\x00binary")
        big = os.path.join(self.root, "big.txt")
        with open(big, "wb") as fh:
            fh.write(b"0" * (CONTENT_SIZE_LIMIT + 1))
            fh.write(b"hello")
        worker = SearchWorker(self.root, content_pattern="hello", backend="python")
        results, _, _ = _run_worker(worker)
        self.assertNotIn("blob.bin", self.paths(results))
        self.assertNotIn("big.txt", self.paths(results))

    # ------------------------------------------------------------- cancellation

    def test_cancel_stops_search(self):
        total = 4
        worker = SearchWorker(self.root, content_pattern="hello", backend="python")
        cancelled_after: list[int] = []

        def stop_after_first(_result):
            cancelled_after.append(1)
            worker.cancel()

        worker.result_found.connect(stop_after_first, Qt.ConnectionType.DirectConnection)
        results, errors, finished = _run_worker(worker)
        self.assertEqual(errors, [])
        self.assertTrue(cancelled_after)
        self.assertGreaterEqual(finished[0], 1)
        self.assertLess(finished[0], total)
        self.assertEqual(finished, [len(results)])
        self.assertTrue(worker.is_cancelled)
        self.assertFalse(worker.isRunning())

    def test_max_results_cap(self):
        worker = SearchWorker(
            self.root, content_pattern="hello", max_results=2, backend="python"
        )
        results, _, finished = _run_worker(worker)
        self.assertEqual(len(results), 2)
        self.assertEqual(finished, [2])

    def test_missing_root_rejected(self):
        with self.assertRaises(ValueError):
            SearchWorker(os.path.join(self.root, "does-not-exist"), backend="python")

    def test_unknown_backend_rejected(self):
        with self.assertRaises(ValueError):
            SearchWorker(self.root, backend="grep")

    # -------------------------------------------------------- fd/rg integration

    @unittest.skipUnless(fd_binary(), "fd is not installed")
    def test_auto_backend_filename_uses_fd(self):
        worker = SearchWorker(self.root, filename_pattern="*.py")
        results, errors, _ = _run_worker(worker)
        self.assertEqual(errors, [])
        self.assertEqual(self.paths(results), {"alpha.py", "sub/gamma.py"})

    @unittest.skipUnless(rg_binary(), "rg is not installed")
    def test_auto_backend_content_uses_rg(self):
        worker = SearchWorker(self.root, content_pattern="hello")
        results, errors, _ = _run_worker(worker)
        self.assertEqual(errors, [])
        self.assertEqual(self.paths(results), {"alpha.py", "beta.txt", "sub/gamma.py", "sub/deep/delta.md"})
        by_file = {os.path.basename(r["path"]): r for r in results}
        self.assertEqual(by_file["alpha.py"]["matched_line_no"], 1)

    @unittest.skipUnless(rg_binary(), "rg is not installed")
    def test_rg_literal_and_regex_modes(self):
        literal = SearchWorker(self.root, content_pattern="print('hello'", backend="rg")
        results, errors, _ = _run_worker(literal)
        self.assertEqual(errors, [])
        self.assertEqual(self.paths(results), {"sub/gamma.py"})
        literal = SearchWorker(self.root, content_pattern="(world)", backend="rg")
        results, errors, _ = _run_worker(literal)
        self.assertEqual(errors, [])  # rg exit 1 = "no matches", not an error
        self.assertEqual(results, [])
        regex = SearchWorker(self.root, content_pattern="world|SECOND", use_regex=True, backend="rg")
        results, errors, _ = _run_worker(regex)
        self.assertEqual(errors, [])
        self.assertEqual(self.paths(results), {"alpha.py", "beta.txt"})


# ------------------------------------------------------------------ trash_undo


class TrashTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = tmp.name
        self.trash_root = os.path.join(self.base, "trash")
        self.home = os.path.join(self.base, "home")
        os.makedirs(self.home)

    def test_move_to_trash_file_fallback(self):
        src = os.path.join(self.home, "note.txt")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write("data")
        trashed = move_to_trash(src, trash_root=self.trash_root)
        self.assertIsNotNone(trashed)
        self.assertFalse(os.path.exists(src))
        self.assertTrue(os.path.isfile(trashed))
        self.assertEqual(os.path.dirname(os.path.dirname(trashed)), self.trash_root)
        self.assertTrue(os.path.isfile(os.path.join(self.trash_root, "files", "note.txt")))
        info = read_trash_info(trashed)
        self.assertEqual(info["path"], src)
        self.assertRegex(info["deletion_date"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")

    def test_move_to_trash_directory_fallback(self):
        src_dir = os.path.join(self.home, "folder")
        os.makedirs(os.path.join(src_dir, "inner"))
        with open(os.path.join(src_dir, "inner", "f.txt"), "w") as fh:
            fh.write("x")
        trashed = move_to_trash(src_dir, trash_root=self.trash_root)
        self.assertFalse(os.path.exists(src_dir))
        self.assertTrue(os.path.isdir(trashed))

    def test_trash_name_collision_dedupe(self):
        for n in (1, 2):
            src = os.path.join(self.home, "a.txt")
            with open(src, "w") as fh:
                fh.write(str(n))
            move_to_trash(src, trash_root=self.trash_root)
        files = sorted(os.listdir(os.path.join(self.trash_root, "files")))
        self.assertEqual(files, ["a.txt", "a.txt.2"])
        infos = sorted(os.listdir(os.path.join(self.trash_root, "info")))
        self.assertEqual(infos, ["a.txt.2.trashinfo", "a.txt.trashinfo"])

    def test_trash_missing_path_raises(self):
        with self.assertRaises(FileNotFoundError):
            move_to_trash(os.path.join(self.home, "ghost"), trash_root=self.trash_root)

    def test_restore_from_trash(self):
        src = os.path.join(self.home, "doc.md")
        with open(src, "w") as fh:
            fh.write("content")
        trashed = move_to_trash(src, trash_root=self.trash_root)
        restore_from_trash(trashed, src)
        self.assertTrue(os.path.isfile(src))
        self.assertFalse(os.path.exists(trashed))
        self.assertIsNone(read_trash_info(trashed))  # sidecar removed
        with open(src, "r", encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "content")

    def test_restore_refuses_to_clobber(self):
        src = os.path.join(self.home, "doc.md")
        with open(src, "w") as fh:
            fh.write("content")
        trashed = move_to_trash(src, trash_root=self.trash_root)
        with open(src, "w") as fh:
            fh.write("new occupant")
        with self.assertRaises(FileExistsError):
            restore_from_trash(trashed, src)

    def test_gio_unavailable_falls_back_to_python(self):
        src = os.path.join(self.home, "note.txt")
        with open(src, "w") as fh:
            fh.write("x")
        with unittest.mock.patch.object(trash_undo, "_gio_ok", False):
            trashed = move_to_trash(src)  # no explicit trash_root -> default XDG root
        self.assertIsNotNone(trashed)
        self.assertFalse(os.path.exists(src))
        expected_root = trash_undo.default_trash_root()
        self.assertEqual(os.path.dirname(os.path.dirname(trashed)), expected_root)
        # clean up the real user trash entry
        restore_from_trash(trashed, src)
        self.assertTrue(os.path.isfile(src))

    @unittest.skipUnless(trash_undo.gio_available(), "gio is not installed")
    def test_gio_trash_integration(self):
        workdir = tempfile.mkdtemp(prefix=".uf-gio-test-", dir=os.path.expanduser("~"))
        self.addCleanup(shutil.rmtree, workdir, ignore_errors=True)
        src = os.path.join(workdir, "gio-test.txt")
        with open(src, "w") as fh:
            fh.write("gio")
        trashed = move_to_trash(src)  # no trash_root -> real gio path
        self.assertFalse(os.path.exists(src), "gio trash left the file in place")
        self.assertIsNotNone(trashed, "gio trashed the file but it could not be located")
        self.assertTrue(os.path.exists(trashed))
        restore_from_trash(trashed, src)
        self.assertTrue(os.path.isfile(src))


class UndoStackTests(unittest.TestCase):
    def setUp(self):
        _ensure_qt_app()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = tmp.name
        self.trash_root = os.path.join(self.base, "trash")
        os.makedirs(os.path.join(self.base, "d1"))
        os.makedirs(os.path.join(self.base, "d2"))
        self.stack = UndoStack()

    def make_file(self, path: str, content: str = "x") -> str:
        with open(path, "w") as fh:
            fh.write(content)
        return path

    def test_undo_redo_rename(self):
        f1 = self.make_file(os.path.join(self.base, "d1", "f.txt"))
        f2 = os.path.join(self.base, "d1", "g.txt")
        os.rename(f1, f2)
        self.stack.record_rename(f1, f2)
        self.assertTrue(self.stack.can_undo)
        self.assertFalse(self.stack.can_redo)
        self.stack.undo()
        self.assertTrue(os.path.isfile(f1))
        self.assertFalse(os.path.exists(f2))
        self.assertFalse(self.stack.can_undo)
        self.assertTrue(self.stack.can_redo)
        self.stack.redo()
        self.assertTrue(os.path.isfile(f2))
        self.assertFalse(os.path.exists(f1))
        self.assertTrue(self.stack.can_undo)

    def test_undo_redo_move(self):
        f1 = self.make_file(os.path.join(self.base, "d1", "m.txt"))
        f2 = os.path.join(self.base, "d2", "m.txt")
        shutil.move(f1, f2)
        self.stack.record_move(f1, f2)
        self.stack.undo()
        self.assertTrue(os.path.isfile(f1))
        self.assertFalse(os.path.exists(f2))
        self.stack.redo()
        self.assertTrue(os.path.isfile(f2))

    def test_undo_redo_trash_full_cycle(self):
        src = self.make_file(os.path.join(self.base, "d1", "t.txt"))
        trashed = move_to_trash(src, trash_root=self.trash_root)
        self.stack.record_trash(src, trashed)
        self.assertFalse(os.path.exists(src))

        self.stack.undo()  # restore from trash
        self.assertTrue(os.path.isfile(src))
        self.assertFalse(os.path.exists(trashed))

        self.stack.redo()  # trash again (destination may be deduped)
        self.assertFalse(os.path.exists(src))
        self.assertTrue(self.stack.can_undo)
        current_dest = self.stack._undo[-1].dest
        self.assertTrue(os.path.exists(current_dest))

        self.stack.undo()  # and back again
        self.assertTrue(os.path.isfile(src))

    def test_undo_order_is_lifo(self):
        a = self.make_file(os.path.join(self.base, "a.txt"))
        b = os.path.join(self.base, "b.txt")
        c = os.path.join(self.base, "c.txt")
        os.rename(a, b)
        self.stack.record_rename(a, b)
        os.rename(b, c)
        self.stack.record_rename(b, c)
        self.stack.undo()
        self.assertTrue(os.path.isfile(b))
        self.assertFalse(os.path.exists(c))
        self.stack.undo()
        self.assertTrue(os.path.isfile(a))
        self.assertFalse(os.path.exists(b))
        self.stack.redo()
        self.stack.redo()
        self.assertTrue(os.path.isfile(c))

    def test_new_record_clears_redo(self):
        a = self.make_file(os.path.join(self.base, "a.txt"))
        b = os.path.join(self.base, "b.txt")
        os.rename(a, b)
        self.stack.record_rename(a, b)
        self.stack.undo()  # file is back at a
        self.assertTrue(self.stack.can_redo)
        c = os.path.join(self.base, "c.txt")
        os.rename(a, c)  # new operation on the restored state
        self.stack.record_rename(a, c)
        self.assertFalse(self.stack.can_redo)

    def test_undo_on_empty_raises(self):
        with self.assertRaises(IndexError):
            self.stack.undo()
        with self.assertRaises(IndexError):
            self.stack.redo()

    def test_undo_failure_leaves_stack_intact(self):
        a = self.make_file(os.path.join(self.base, "a.txt"))
        b = os.path.join(self.base, "b.txt")
        os.rename(a, b)
        self.stack.record_rename(a, b)
        os.remove(b)  # sabotage: target of the undo is gone
        with self.assertRaises(FileNotFoundError):
            self.stack.undo()
        self.assertTrue(self.stack.can_undo)  # op was not consumed
        self.assertFalse(self.stack.can_redo)

    def test_signals_emitted(self):
        events: list[str] = []
        self.stack.stack_changed.connect(lambda: events.append("changed"))
        a = self.make_file(os.path.join(self.base, "a.txt"))
        b = os.path.join(self.base, "b.txt")
        os.rename(a, b)
        self.stack.record_rename(a, b)
        self.stack.undo()
        self.stack.redo()
        self.assertEqual(events, ["changed", "changed", "changed"])
        self.assertEqual(self.stack._undo[-1].to_dict(), {"kind": "rename", "src": a, "dest": b})


# ----------------------------------------------------------------- archive_ops


class ArchiveOpsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = tmp.name
        self.src = os.path.join(self.base, "src")
        os.makedirs(os.path.join(self.src, "sub", "deep"))
        os.makedirs(os.path.join(self.src, "empty_dir"))
        self.write(os.path.join(self.src, "a.txt"), "alpha")
        self.write(os.path.join(self.src, "sub", "b.txt"), "beta")
        self.write(os.path.join(self.src, "sub", "deep", "c.txt"), "gamma")

    def write(self, path: str, content: str):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(content)

    def tree_set(self, root: str) -> set[str]:
        found = set()
        for dirpath, dirs, files in os.walk(root):
            rel = os.path.relpath(dirpath, root)
            if rel != ".":
                found.add(rel)
            for name in files:
                found.add(os.path.normpath(os.path.join(rel, name)))
        return found

    def assert_roundtrip(self, suffix: str):
        dest = os.path.join(self.base, f"out{suffix}")
        archive_ops.create_archive([self.src], dest)
        names = {m["name"].rstrip("/") for m in archive_ops.list_archive(dest)}
        self.assertEqual(
            names,
            {"src", "src/a.txt", "src/sub", "src/sub/b.txt", "src/sub/deep", "src/sub/deep/c.txt", "src/empty_dir"},
        )
        dest_dir = os.path.join(self.base, "extracted")
        archive_ops.extract_archive(dest, dest_dir)
        extracted = self.tree_set(os.path.join(dest_dir, "src"))
        self.assertEqual(extracted, self.tree_set(self.src))
        with open(os.path.join(dest_dir, "src", "sub", "deep", "c.txt")) as fh:
            self.assertEqual(fh.read(), "gamma")

    # ------------------------------------------------------------- roundtrips

    def test_zip_roundtrip(self):
        self.assert_roundtrip(".zip")

    def test_tar_gz_roundtrip(self):
        self.assert_roundtrip(".tar.gz")

    def test_tgz_roundtrip(self):
        self.assert_roundtrip(".tgz")

    def test_tar_bz2_roundtrip(self):
        self.assert_roundtrip(".tar.bz2")

    def test_tar_xz_roundtrip(self):
        self.assert_roundtrip(".tar.xz")

    def test_plain_tar_roundtrip(self):
        self.assert_roundtrip(".tar")

    def test_multiple_sources(self):
        dest = os.path.join(self.base, "multi.zip")
        archive_ops.create_archive(
            [os.path.join(self.src, "a.txt"), os.path.join(self.src, "sub")], dest
        )
        dest_dir = os.path.join(self.base, "extracted2")
        archive_ops.extract_archive(dest, dest_dir)
        self.assertEqual(
            self.tree_set(dest_dir),
            {"a.txt", "sub", "sub/b.txt", "sub/deep", "sub/deep/c.txt"},
        )

    def test_list_member_fields(self):
        dest = os.path.join(self.base, "fields.zip")
        archive_ops.create_archive([self.src], dest)
        members = {m["name"]: m for m in archive_ops.list_archive(dest)}
        self.assertFalse(members["src/a.txt"]["is_dir"])
        self.assertEqual(members["src/a.txt"]["size"], 5)
        self.assertTrue(members["src/empty_dir"]["is_dir"])
        self.assertEqual(members["src/empty_dir"]["size"], 0)

    def test_create_missing_source_raises(self):
        with self.assertRaises(FileNotFoundError):
            archive_ops.create_archive([os.path.join(self.base, "nope")], os.path.join(self.base, "x.zip"))

    def test_create_empty_sources_raises(self):
        with self.assertRaises(ValueError):
            archive_ops.create_archive([], os.path.join(self.base, "x.zip"))

    # ------------------------------------------------------- traversal defense

    def test_zip_parent_traversal_rejected(self):
        evil = os.path.join(self.base, "evil.zip")
        with zipfile.ZipFile(evil, "w") as zf:
            zf.writestr("../evil.txt", "escaped")
        with self.assertRaises(archive_ops.ArchiveTraversalError):
            archive_ops.extract_archive(evil, os.path.join(self.base, "dest"))
        self.assertFalse(os.path.exists(os.path.join(self.base, "evil.txt")))

    def test_zip_nested_traversal_rejected(self):
        evil = os.path.join(self.base, "evil2.zip")
        with zipfile.ZipFile(evil, "w") as zf:
            zf.writestr("ok.txt", "fine")
            zf.writestr("sub/../../evil.txt", "escaped")
        with self.assertRaises(archive_ops.ArchiveTraversalError):
            archive_ops.extract_archive(evil, os.path.join(self.base, "dest2"))
        self.assertFalse(os.path.exists(os.path.join(self.base, "evil.txt")))

    def test_zip_absolute_path_rejected(self):
        evil = os.path.join(self.base, "evil3.zip")
        with zipfile.ZipFile(evil, "w") as zf:
            zf.writestr("/tmp/uf-evil-abs.txt", "escaped")
        with self.assertRaises(archive_ops.ArchiveTraversalError):
            archive_ops.extract_archive(evil, os.path.join(self.base, "dest3"))
        self.assertFalse(os.path.exists("/tmp/uf-evil-abs.txt"))

    def _write_evil_tar(self, path: str, add_member):
        with tarfile.open(path, "w") as tf:
            data = b"fine"
            info = tarfile.TarInfo("ok.txt")
            info.size = len(data)
            tf.addfile(info, BytesIO(data))
            add_member(tf)

    def test_tar_parent_traversal_rejected(self):
        evil = os.path.join(self.base, "evil.tar")
        self._write_evil_tar(evil, lambda tf: self._add_tar_file(tf, "../evil.txt", b"escaped"))
        with self.assertRaises(archive_ops.ArchiveTraversalError):
            archive_ops.extract_archive(evil, os.path.join(self.base, "dest4"))
        self.assertFalse(os.path.exists(os.path.join(self.base, "evil.txt")))

    def test_tar_absolute_path_rejected(self):
        evil = os.path.join(self.base, "evil_abs.tar")
        self._write_evil_tar(evil, lambda tf: self._add_tar_file(tf, "/tmp/uf-evil-abs2.txt", b"x"))
        with self.assertRaises(archive_ops.ArchiveTraversalError):
            archive_ops.extract_archive(evil, os.path.join(self.base, "dest5"))
        self.assertFalse(os.path.exists("/tmp/uf-evil-abs2.txt"))

    def test_tar_symlink_escape_rejected(self):
        evil = os.path.join(self.base, "evil_link.tar")
        self._write_evil_tar(
            evil,
            lambda tf: self._add_tar_link(tf, "link", "/etc/passwd"),
        )
        with self.assertRaises(archive_ops.ArchiveTraversalError):
            archive_ops.extract_archive(evil, os.path.join(self.base, "dest6"))

    def test_tar_relative_symlink_escape_rejected(self):
        evil = os.path.join(self.base, "evil_rel_link.tar")
        self._write_evil_tar(
            evil,
            lambda tf: self._add_tar_link(tf, "sub/link", "../../../outside.txt"),
        )
        with self.assertRaises(archive_ops.ArchiveTraversalError):
            archive_ops.extract_archive(evil, os.path.join(self.base, "dest7"))

    def _add_tar_file(self, tf: tarfile.TarFile, name: str, data: bytes):
        info = tarfile.TarInfo(name)
        info.size = len(data)
        tf.addfile(info, BytesIO(data))

    def _add_tar_link(self, tf: tarfile.TarFile, name: str, linkname: str):
        info = tarfile.TarInfo(name)
        info.type = tarfile.SYMTYPE
        info.linkname = linkname
        tf.addfile(info)

    # ------------------------------------------------------------ error paths

    def test_unsupported_suffix_rejected(self):
        rar = os.path.join(self.base, "thing.rar")
        with open(rar, "w") as fh:
            fh.write("not really")
        with self.assertRaises(archive_ops.UnsupportedArchiveError):
            archive_ops.list_archive(rar)
        with self.assertRaises(archive_ops.UnsupportedArchiveError):
            archive_ops.extract_archive(rar, os.path.join(self.base, "dest8"))
        with self.assertRaises(archive_ops.UnsupportedArchiveError):
            archive_ops.create_archive([self.src], os.path.join(self.base, "thing.rar"))

    def test_missing_archive_raises(self):
        with self.assertRaises(FileNotFoundError):
            archive_ops.list_archive(os.path.join(self.base, "ghost.zip"))
        with self.assertRaises(FileNotFoundError):
            archive_ops.extract_archive(os.path.join(self.base, "ghost.zip"), self.base)

    def test_corrupt_zip_raises_archive_error(self):
        bad = os.path.join(self.base, "bad.zip")
        with open(bad, "wb") as fh:
            fh.write(b"this is not a zip file")
        with self.assertRaises(archive_ops.ArchiveError):
            archive_ops.list_archive(bad)

    def test_corrupt_tar_raises_archive_error(self):
        bad = os.path.join(self.base, "bad.tar.gz")
        with open(bad, "wb") as fh:
            fh.write(b"\x1f\x8b not really gzip")
        with self.assertRaises(archive_ops.ArchiveError):
            archive_ops.list_archive(bad)

    def test_zstd_unavailable_raises(self):
        dest = os.path.join(self.base, "out.tar.zst")
        with unittest.mock.patch.object(archive_ops, "_zstd_module", return_value=None):
            with self.assertRaises(archive_ops.UnsupportedArchiveError):
                archive_ops.create_archive([self.src], dest)
            with open(dest, "wb") as fh:
                fh.write(b"stub")
            with self.assertRaises(archive_ops.UnsupportedArchiveError):
                archive_ops.list_archive(dest)

    def test_7z_unavailable_raises(self):
        dest = os.path.join(self.base, "out.7z")
        with unittest.mock.patch.object(archive_ops, "_7z_binary", return_value=None):
            with self.assertRaises(archive_ops.UnsupportedArchiveError):
                archive_ops.create_archive([self.src], dest)
            with open(dest, "wb") as fh:
                fh.write(b"stub")
            with self.assertRaises(archive_ops.UnsupportedArchiveError):
                archive_ops.list_archive(dest)

    def test_format_detection(self):
        self.assertEqual(archive_ops.archive_format("x.zip"), "zip")
        self.assertEqual(archive_ops.archive_format("x.tar.gz"), "tar")
        self.assertEqual(archive_ops.archive_format("x.TGZ"), "tar")
        self.assertEqual(archive_ops.archive_format("x.tar.bz2"), "tar")
        self.assertEqual(archive_ops.archive_format("x.tar.xz"), "tar")
        self.assertEqual(archive_ops.archive_format("x.tar.zst"), "tar_zst")
        self.assertEqual(archive_ops.archive_format("x.7z"), "7z")
        self.assertIsNone(archive_ops.archive_format("x.rar"))
        self.assertIsNone(archive_ops.archive_format("x.tar.gz.bak"))


# ------------------------------------------------------------------ git_status


class GitStatusAsyncTests(unittest.TestCase):
    """get_git_status_async: synchronous cache hit, threaded miss, None outside."""

    def setUp(self):
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        git_status.clear_cache()
        self.addCleanup(git_status.clear_cache)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = tmp.name
        self.repo = os.path.join(self.base, "repo")
        os.makedirs(self.repo)
        self.git("init")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test")
        self.git("config", "commit.gpgsign", "false")
        self.write("file.txt", "one\n")
        self.git("add", ".")
        self.git("commit", "-m", "init")
        git_status.clear_cache()

    def git(self, *args) -> str:
        proc = subprocess.run(
            ["git", "-C", self.repo, *args], capture_output=True, text=True, timeout=10
        )
        if proc.returncode != 0:
            self.fail(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
        return proc.stdout.strip()

    def write(self, rel: str, content: str):
        with open(os.path.join(self.repo, rel), "w") as fh:
            fh.write(content)

    def test_cache_miss_fires_callback_then_second_call_is_synchronous(self):
        done = threading.Event()
        seen = []

        def on_ready(info):
            seen.append(info)
            done.set()

        git_status.get_git_status_async(self.repo, on_ready)
        self.assertTrue(done.wait(timeout=10), "async callback never fired")
        self.assertEqual(len(seen), 1)
        self.assertIn(seen[0].get("branch"), ("main", "master"))
        # Fresh cache: the second async call answers synchronously.
        sync_seen = []
        git_status.get_git_status_async(self.repo, sync_seen.append)
        self.assertEqual(len(sync_seen), 1)
        self.assertEqual(sync_seen[0].get("branch"), seen[0].get("branch"))

    def test_outside_repo_calls_back_with_none_synchronously(self):
        seen = []
        git_status.get_git_status_async(self.base, seen.append)
        self.assertEqual(seen, [None])


class GitStatusTests(unittest.TestCase):
    def setUp(self):
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        git_status.clear_cache()
        self.addCleanup(git_status.clear_cache)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = tmp.name
        self.repo = os.path.join(self.base, "repo")
        os.makedirs(self.repo)
        self.git("init")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test")
        self.git("config", "commit.gpgsign", "false")
        self.write("file.txt", "one\n")
        self.git("add", ".")
        self.git("commit", "-m", "init")
        git_status.clear_cache()

    def git(self, *args) -> str:
        proc = subprocess.run(
            ["git", "-C", self.repo, *args], capture_output=True, text=True, timeout=10
        )
        if proc.returncode != 0:
            self.fail(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
        return proc.stdout.strip()

    def write(self, rel: str, content: str):
        with open(os.path.join(self.repo, rel), "w") as fh:
            fh.write(content)

    def test_git_timeout_is_two_seconds(self):
        self.assertEqual(git_status.GIT_TIMEOUT_S, 2.0)

    def test_repo_detection(self):
        self.assertTrue(git_status.is_git_repo(self.repo))
        subdir = os.path.join(self.repo, "sub")
        os.makedirs(subdir)
        self.assertTrue(git_status.is_git_repo(subdir))
        self.assertEqual(git_status.find_repo_root(subdir), self.repo)
        self.assertEqual(git_status.find_repo_root(self.base), None)
        self.assertFalse(git_status.is_git_repo(self.base))

    def test_outside_repo_returns_empty_status(self):
        status = git_status.get_git_status(self.base)
        self.assertIsNone(status["branch"])
        self.assertIsNone(status["root"])
        self.assertEqual(status["files"], {})

    def test_branch_name(self):
        expected = self.git("rev-parse", "--abbrev-ref", "HEAD")
        status = git_status.get_git_status(self.repo, force_refresh=True)
        self.assertEqual(status["branch"], expected)
        self.assertEqual(status["root"], self.repo)
        self.assertEqual(status["files"], {})

    def test_status_lifecycle(self):
        # clean
        status = git_status.get_git_status(self.repo, force_refresh=True)
        self.assertEqual(status["files"], {})
        # modified worktree
        self.write("file.txt", "changed\n")
        status = git_status.get_git_status(self.repo, force_refresh=True)
        self.assertEqual(status["files"], {"file.txt": "M"})
        # untracked file
        self.write("new.txt", "hello\n")
        status = git_status.get_git_status(self.repo, force_refresh=True)
        self.assertEqual(status["files"], {"file.txt": "M", "new.txt": "?"})
        # staged file
        self.git("add", "new.txt")
        status = git_status.get_git_status(self.repo, force_refresh=True)
        self.assertEqual(status["files"], {"file.txt": "M", "new.txt": "A"})
        # worktree deletion
        os.remove(os.path.join(self.repo, "file.txt"))
        status = git_status.get_git_status(self.repo, force_refresh=True)
        self.assertEqual(status["files"], {"file.txt": "D", "new.txt": "A"})
        # commit, then rename with git mv
        self.write("file.txt", "changed\n")
        self.git("add", "-A")
        self.git("commit", "-m", "second")
        self.git("mv", "file.txt", "renamed.txt")
        status = git_status.get_git_status(self.repo, force_refresh=True)
        self.assertEqual(status["files"], {"renamed.txt": "R"})

    def test_cache_serves_stale_result_until_ttl_or_clear(self):
        first = git_status.get_git_status(self.repo, force_refresh=True)
        self.write("stale.txt", "cache me\n")  # repo changes under the cache
        second = git_status.get_git_status(self.repo)
        self.assertEqual(second, first)  # still cached
        self.assertNotIn("stale.txt", second["files"])
        refreshed = git_status.get_git_status(self.repo, force_refresh=True)
        self.assertIn("stale.txt", refreshed["files"])
        self.assertEqual(refreshed["files"]["stale.txt"], "?")

    def test_timeout_is_handled_gracefully(self):
        with unittest.mock.patch.object(
            git_status.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired(cmd="git", timeout=2),
        ):
            status = git_status.get_git_status(self.repo, force_refresh=True)
        self.assertIsNone(status["branch"])
        self.assertEqual(status["files"], {})
        self.assertEqual(status["root"], self.repo)

    def test_detached_head_reports_no_branch(self):
        self.git("checkout", "--detach")
        status = git_status.get_git_status(self.repo, force_refresh=True)
        self.assertIsNone(status["branch"])

    def test_cache_copies_do_not_share_state(self):
        first = git_status.get_git_status(self.repo, force_refresh=True)
        first["files"]["mutated"] = "M"
        second = git_status.get_git_status(self.repo)
        self.assertNotIn("mutated", second["files"])


if __name__ == "__main__":
    unittest.main()
