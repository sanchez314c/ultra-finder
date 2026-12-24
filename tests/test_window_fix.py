"""Durable regression tests for the Omarchy native Wayland window fix.

Stdlib only (unittest + unittest.mock) — no test framework added, per doctrine.
Qt portions run with QT_QPA_PLATFORM=offscreen and an isolated
ULTRAFINDER_CONFIG_DIR so they never touch user data and never open windows.

Run:  .venv/bin/python -m unittest discover -s tests -v
"""

import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "src")

# Isolation MUST be set before any core module import (settings reads env at
# import time) and before Qt picks a platform.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_TEST_CFG = tempfile.mkdtemp(prefix="uf-test-cfg-")
os.environ.setdefault("ULTRAFINDER_CONFIG_DIR", _TEST_CFG)

sys.path.insert(0, SRC)


# ─────────────────────────── launcher contract ───────────────────────────

class LauncherContractTests(unittest.TestCase):
    """run-source-linux.sh: non-destructive, explicit interpreter, real checks."""

    def setUp(self):
        with open(os.path.join(REPO, "run-source-linux.sh")) as f:
            self.script = f.read()

    def test_no_destructive_cleanup(self):
        """Regression guard: the launcher must never rm an environment."""
        self.assertNotIn("rm -rf", self.script, "launcher must not rm -rf anything")
        self.assertNotRegex(self.script, r"\brm\s+-[a-zA-Z]*r", "no recursive rm allowed")

    def test_no_stale_activation(self):
        self.assertNotRegex(self.script, r"source\s+\S*activate", "no venv activation; invoke interpreter explicitly")

    def test_checks_pyqt6_widgets_and_pil(self):
        self.assertIn("import PyQt6.QtWidgets, PIL", self.script)

    def test_explicit_interpreter_launch(self):
        self.assertIn('"$PY" src/main.py "$@"', self.script)
        self.assertIn(".venv-fresh/bin/python -m pip install", self.script)

    def test_preserves_existing_environments(self):
        """Broken envs must be left in place; fresh env is a separate dir."""
        self.assertIn(".venv-fresh", self.script)
        self.assertNotIn("rm -rf .venv", self.script)
        self.assertNotIn("rm -rf venv", self.script)


# ─────────────────────────── desktop detection ───────────────────────────

class DesktopDetectionTests(unittest.TestCase):
    def test_app_chrome_by_default(self):
        from core.desktop import detect_desktop

        env = {"XDG_CURRENT_DESKTOP": "GNOME"}
        self.assertEqual(detect_desktop(env), "app")
        self.assertEqual(detect_desktop({}), "app")

    def test_compositor_on_hyprland(self):
        from core.desktop import detect_desktop

        self.assertEqual(detect_desktop({"HYPRLAND_INSTANCE_SIGNATURE": "s"}), "compositor")
        self.assertEqual(detect_desktop({"XDG_CURRENT_DESKTOP": "Hyprland"}), "compositor")
        self.assertEqual(detect_desktop({"XDG_CURRENT_DESKTOP": "hyprland,snaps"}), "compositor")

    def test_constants(self):
        from core.desktop import APP_MARGIN, DEFAULT_HEIGHT, DEFAULT_WIDTH, PANEL_RADIUS, RESIZE_GRAB_WIDTH

        self.assertEqual((DEFAULT_WIDTH, DEFAULT_HEIGHT), (1600, 900))
        self.assertEqual(PANEL_RADIUS, 20)
        self.assertEqual(APP_MARGIN, 18)
        self.assertEqual(RESIZE_GRAB_WIDTH, 6)


class CompositorChromeRuleTests(unittest.TestCase):
    """On Hyprland the app installs its own chrome rule at startup — no user
    compositor config edit. Everywhere else it is a silent no-op (the
    app-chrome fallback renders itself and is the verified out-of-the-box
    path, e.g. Ubuntu)."""

    def test_installs_rule_on_hyprland(self):
        import unittest.mock

        from core import desktop

        with unittest.mock.patch.object(desktop.subprocess, "run") as run:
            run.return_value = unittest.mock.Mock(returncode=0, stdout="ok")
            ok = desktop.ensure_compositor_chrome({"HYPRLAND_INSTANCE_SIGNATURE": "s"})
        self.assertTrue(ok)
        cmd = run.call_args[0][0]
        self.assertEqual(cmd[:2], ["hyprctl", "eval"])
        self.assertIn("hl.window_rule", cmd[2])
        self.assertIn('class = "ultrafinder"', cmd[2])
        self.assertIn("rounding = 20", cmd[2])
        self.assertIn("border_size = 0", cmd[2])
        self.assertIn("hyprbars:no_bar", cmd[2])
        self.assertIn("1600 900", cmd[2])
        # Omarchy's looknfeel catch-all sets no_shadow=true for every window;
        # the rule must explicitly re-enable it or the window renders flat.
        self.assertIn("no_shadow = false", cmd[2])

    def test_noop_off_hyprland(self):
        import unittest.mock

        from core import desktop

        with unittest.mock.patch.object(desktop.subprocess, "run") as run:
            ok = desktop.ensure_compositor_chrome({"XDG_CURRENT_DESKTOP": "GNOME"})
        self.assertFalse(ok)
        run.assert_not_called()

    def test_survives_missing_hyprctl(self):
        import unittest.mock

        from core import desktop

        with unittest.mock.patch.object(desktop.subprocess, "run", side_effect=FileNotFoundError):
            self.assertFalse(desktop.ensure_compositor_chrome({"HYPRLAND_INSTANCE_SIGNATURE": "s"}))

    def test_main_calls_ensure_before_window_show(self):
        with open(os.path.join(REPO, "src", "main.py")) as f:
            src = f.read()
        self.assertIn("ensure_compositor_chrome()", src)
        self.assertLess(
            src.index("ensure_compositor_chrome()"),
            src.index("window.show()"),
            "the rule must be installed before the window maps",
        )


class ThemeQssZoomTests(unittest.TestCase):
    """font_scale in generate_qss scales every px font size (zoom engine)."""

    def test_font_scale_multiplies_px_sizes(self):
        import re

        from core.themes import generate_qss

        base = generate_qss("neo-noir-glass")
        scaled = generate_qss("neo-noir-glass", font_scale=1.5)
        self.assertTrue(base)
        base_sizes = [int(x) for x in re.findall(r"font-size: (\d+)px", base)]
        scaled_sizes = [int(x) for x in re.findall(r"font-size: (\d+)px", scaled)]
        self.assertTrue(base_sizes)
        self.assertEqual(len(base_sizes), len(scaled_sizes))
        for b, s in zip(base_sizes, scaled_sizes):
            self.assertEqual(s, max(8, round(b * 1.5)))

    def test_font_scale_default_is_identity(self):
        from core.themes import generate_qss

        self.assertEqual(generate_qss("neo-noir-glass"), generate_qss("neo-noir-glass", font_scale=1.0))


# ─────────────────────────── dual pane / tab join ───────────────────────────

class SplitPaneTests(unittest.TestCase):
    """Two tabs join into a left/right split; the sidebar centers between
    the panes in split view and returns to the left edge in single pane."""

    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])
        # Omarchy session shells carry BOTH signals (UWSM exports
        # XDG_CURRENT_DESKTOP=Hyprland); scrub both or detection sees a
        # compositor that isn't under test.
        os.environ.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
        os.environ.pop("XDG_CURRENT_DESKTOP", None)
        import app as appmod

        cls.appmod = appmod

    def _make_window(self):
        try:
            win = self.appmod.UltraFinderApp()
        finally:
            pass
        win.show()
        self.app.processEvents()
        self.addCleanup(win.close)
        self.addCleanup(self.app.processEvents)
        return win

    def _win(self):
        import tempfile

        win = self._make_window()
        self._tmp = tempfile.mkdtemp(prefix="uf-split-")
        win.panel1.add_tab(self._tmp)
        win.panel1.tab_bar.setCurrentIndex(win.panel1.tab_bar.count() - 1)
        return win

    def test_dual_pane_moves_sidebar_to_center(self):
        win = self._win()
        self.assertEqual(win.body_splitter.indexOf(win.sidebar), 0)
        win._toggle_dual_pane(True)
        self.assertTrue(win._dual_pane)
        self.assertEqual(win.body_splitter.indexOf(win.panel1), 0)
        self.assertEqual(win.body_splitter.indexOf(win.sidebar), 1)
        self.assertEqual(win.body_splitter.indexOf(win.panel2), 2)
        self.assertTrue(win.panel2.isVisibleTo(win.body_splitter))
        win._toggle_dual_pane(False)
        self.assertEqual(win.body_splitter.indexOf(win.sidebar), 0)
        self.assertFalse(win.panel2.isVisibleTo(win.body_splitter))

    def test_move_tab_to_other_pane_enables_split_and_centers_sidebar(self):
        win = self._win()
        moved_path = win.panel1.current_path()
        win.panel1.move_tab_requested.emit(win.panel1.tab_bar.currentIndex())
        self.assertTrue(win._dual_pane)
        self.assertEqual(win.body_splitter.indexOf(win.sidebar), 1)
        self.assertEqual(win.panel2.current_path(), moved_path)
        self.assertGreaterEqual(win.panel1.tab_bar.count(), 1)

    def test_take_tab_refuses_last_tab(self):
        win = self._win()
        # Session restore may add extra tabs on boot; normalize to exactly 2.
        while win.panel1.tab_bar.count() > 2:
            win.panel1.take_tab(0)
        first = win.panel1.take_tab(0)
        self.assertIsNotNone(first)
        self.assertIsNone(win.panel1.take_tab(0))  # one tab left: refused
        self.assertEqual(win.panel1.tab_bar.count(), 1)

    def test_tab_drop_from_other_pane_moves_it(self):
        win = self._win()
        kept_path = win.panel1.current_path()
        win._on_tab_drop(win.panel2, "left", win.panel1.tab_bar.currentIndex())
        self.assertTrue(win._dual_pane)
        self.assertEqual(win.panel2.current_path(), kept_path)

    def test_typed_path_navigates(self):
        import tempfile as tf

        win = self._win()
        target = tf.mkdtemp(prefix="uf-goto-")
        win.panel1.toolbar.path_field.setText(target)
        win.panel1.toolbar._emit_path()
        self.assertEqual(win.panel1.current_path(), target)

    def test_path_error_signal_on_missing_folder(self):
        win = self._win()
        seen = []
        win.panel1.path_error.connect(seen.append)
        win.panel1.toolbar.path_field.setText("/definitely/not/a/real/dir-xyz")
        win.panel1.toolbar._emit_path()
        self.assertTrue(seen and "No such folder" in seen[0])


# ─────────────────────── Hyprland controls (fake exec) ───────────────────────

def _clients_fixture(ours_address="0xAAA", extra_ours=False):
    clients = [
        {"address": "0xOTHER", "pid": 99999, "class": "kitty"},
        {"address": ours_address, "pid": 4242, "class": "ultrafinder", "at": [10, 20], "size": [1600, 900]},
        {"address": "0xWRONGCLASS", "pid": 4242, "class": "kitty"},
    ]
    if extra_ours:
        clients.append({"address": "0xBBB", "pid": 4242, "class": "ultrafinder", "at": [0, 0], "size": [800, 600]})
    return clients


class FakeExec:
    """Records invocations; programmable replies/failures. Never touches the
    real compositor."""

    def __init__(self, clients=None, fail_files=(), reply="ok", lua_reply=None):
        self.calls = []
        self.clients = clients if clients is not None else _clients_fixture()
        self.fail_files = set(fail_files)
        self.reply = reply
        self.lua_reply = lua_reply  # None → use reply; else override hl.dsp dispatches

    def __call__(self, file, args, timeout=5.0):
        self.calls.append((file, list(args)))
        if file in self.fail_files:
            raise RuntimeError(f"{file} failed (fixture)")
        if file == "hyprctl" and args and args[0] == "clients":
            import json

            return json.dumps(self.clients)
        if file == "hyprctl" and args and args[0] == "version":
            return "Hyprland, version 0.56\nok"
        if (
            file == "hyprctl"
            and args
            and args[0] == "dispatch"
            and len(args) > 1
            and "hl.dsp" in args[1]
            and self.lua_reply is not None
        ):
            return self.lua_reply
        return self.reply + "\n"


class HyprlandControlsTests(unittest.TestCase):
    PID = 4242

    def test_address_matches_pid_and_class(self):
        from core.hyprland_window import own_window_address

        ex = FakeExec()
        self.assertEqual(own_window_address(self.PID, "ultrafinder", ex), "0xAAA")

    def test_address_rejects_wrong_class_or_pid(self):
        from core.hyprland_window import own_window_address

        ex = FakeExec()
        self.assertIsNone(own_window_address(self.PID, "otherapp", ex))
        self.assertIsNone(own_window_address(12345, "ultrafinder", ex))

    def test_minimize_uses_omarchy_script_with_address(self):
        from core.hyprland_window import minimize

        ex = FakeExec()
        self.assertTrue(minimize(self.PID, "ultrafinder", ex))
        script_calls = [c for c in ex.calls if c[0] == "omarchy-hyprland-window-minimize"]
        self.assertEqual(script_calls, [("omarchy-hyprland-window-minimize", ["0xAAA"])])
        # Exactly one targeted call: no focus-based fallback fired.
        self.assertEqual(len(script_calls), 1)

    def test_minimize_falls_back_to_lua_then_classic(self):
        from core.hyprland_window import minimize

        ex = FakeExec(fail_files={"omarchy-hyprland-window-minimize"})
        self.assertTrue(minimize(self.PID, "ultrafinder", ex))
        dispatches = [c[1][1] for c in ex.calls if c[0] == "hyprctl" and c[1][:1] == ["dispatch"]]
        self.assertTrue(any("hl.dsp.window.move" in d and "special:minimized" in d for d in dispatches))

    def test_minimize_falls_back_to_movetoworkspacesilent(self):
        from core.hyprland_window import minimize

        # omarchy script fails, Lua dispatcher declines, classic path succeeds.
        ex = FakeExec(fail_files={"omarchy-hyprland-window-minimize"}, reply="ok", lua_reply="not-ok")
        self.assertTrue(minimize(self.PID, "ultrafinder", ex))
        dispatches = [c[1][1] for c in ex.calls if c[0] == "hyprctl" and c[1][:1] == ["dispatch"]]
        self.assertTrue(any(d.startswith("movetoworkspacesilent special:minimized,address:0xAAA") for d in dispatches))

    def test_toggle_maximize_uses_lua_fullscreen_toggle(self):
        from core.hyprland_window import toggle_maximize

        ex = FakeExec()
        self.assertTrue(toggle_maximize(self.PID, "ultrafinder", ex))
        dispatches = [c[1][1] for c in ex.calls if c[0] == "hyprctl" and c[1][:1] == ["dispatch"]]
        self.assertEqual(len(dispatches), 1)
        self.assertIn('hl.dsp.window.fullscreen({ mode = "maximized"', dispatches[0])
        self.assertIn('action = "toggle"', dispatches[0])
        self.assertIn('window = "address:0xAAA"', dispatches[0])

    def test_toggle_maximize_classic_fallback(self):
        from core.hyprland_window import toggle_maximize

        # Lua dispatcher declines; classic focus+fullscreen succeeds.
        ex = FakeExec(reply="ok", lua_reply="not-ok")
        self.assertTrue(toggle_maximize(self.PID, "ultrafinder", ex))
        dispatches = [" ".join(c[1][1:]) for c in ex.calls if c[0] == "hyprctl" and c[1][:1] == ["dispatch"]]
        self.assertIn("focuswindow address:0xAAA", dispatches)
        self.assertIn("fullscreen 1", dispatches)

    def test_returns_false_when_hyprctl_unreachable(self):
        from core.hyprland_window import minimize, toggle_maximize

        def dead_exec(file, args, timeout=5.0):
            raise RuntimeError("no compositor")

        self.assertFalse(minimize(self.PID, "ultrafinder", dead_exec))
        self.assertFalse(toggle_maximize(self.PID, "ultrafinder", dead_exec))

    def test_returns_false_when_no_matching_window(self):
        from core.hyprland_window import minimize

        ex = FakeExec(clients=[{"address": "0xX", "pid": 1, "class": "kitty"}])
        self.assertFalse(minimize(self.PID, "ultrafinder", ex))


# ─────────────────────── portal dialogs (mocked DBus) ───────────────────────

class _FakeReply:
    def __init__(self, path=None):
        self._path = path

    def errorName(self):
        return "" if self._path else "org.freedesktop.DBus.Error.ServiceUnknown"

    def arguments(self):
        return [self._path] if self._path else []


class _FakeObjectPath:
    """Stands in for PyQt6.QtDBus.QDBusObjectPath (real handle via .path())."""

    def __init__(self, p):
        self._p = p

    def path(self):
        return self._p


class _FakeInterface:
    last_call = None
    handler = None
    respond_uris = None  # list → respond OK with these; None → cancel code 1

    def __init__(self, *a, **k):
        pass

    def isValid(self):
        return True

    def call(self, method, parent_window, title, options):
        # Real FileChooser signature: (parent_window: str, title: str, options: dict).
        from PyQt6.QtCore import QTimer

        _FakeInterface.last_call = (method, parent_window, title, dict(options))
        reply = _FakeReply("/org/freedesktop/portal/desktop/request/1_42/tok")
        # Simulate the portal Response firing inside the running event loop
        # (handler was subscribed before the request, per the portal spec).
        QTimer.singleShot(0, _FakeInterface.fire)
        return reply

    # Class-level hook used by the fake bus to simulate the Response signal.
    @classmethod
    def fire(cls):
        code = 0 if cls.respond_uris is not None else 1
        results = {"uris": cls.respond_uris} if cls.respond_uris is not None else {}
        if cls.handler:
            cls.handler(code, results)


class _FakeBus:
    baseService = ":1.42"

    def isConnected(self):
        return True

    def interface(self):
        raise AssertionError("bus.interface() must not be needed by the request path")

    def isServiceRegistered(self, service):
        r = mock.Mock()
        r.value = True
        return r

    def connect(self, service, path, iface, name, handler):
        _FakeInterface.handler = handler  # store; test fires it explicitly

    def disconnect(self, *args):
        _FakeInterface.handler = None


class PortalDialogTests(unittest.TestCase):
    """Confirms Qt portal request signatures and cancellation semantics."""

    @classmethod
    def setUpClass(cls):
        # QEventLoop/QTimer need an application object; full QApplication
        # (shared with WindowBehaviorTests if it runs first).
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def _patch_dbus(self, respond_uris=None):
        _FakeInterface.respond_uris = respond_uris
        _FakeInterface.last_call = None
        _FakeInterface.handler = None
        import core.portal_dialogs as pd

        patches = [
            mock.patch("PyQt6.QtDBus.QDBusConnection.sessionBus", return_value=_FakeBus()),
            mock.patch("PyQt6.QtDBus.QDBusInterface", _FakeInterface),
            mock.patch.object(pd, "portal_available", return_value=True),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        return pd

    def test_openfile_signature(self):
        pd = self._patch_dbus(respond_uris=["file:///tmp"])
        parent = mock.Mock()
        result = pd.get_existing_directory(parent, "Pick a folder", "/tmp")
        self.assertEqual(result, "/tmp")  # /tmp exists → isdir check passes
        method, parent_window, title, options = _FakeInterface.last_call
        self.assertEqual(method, "OpenFile")
        # Real FileChooser signature: parent_window is "" (portal is parentless).
        self.assertEqual(parent_window, "")
        self.assertIsInstance(title, str)
        self.assertEqual(options["directory"], True)  # variant marshals as 'b'
        self.assertEqual(options["multiple"], False)
        self.assertIsInstance(options["handle_token"], str)
        # current_folder: null-terminated bytestring (ay) as QByteArray.
        self.assertEqual(bytes(options["current_folder"]), b"/tmp\x00")

    def test_openfile_filter_signature(self):
        pd = self._patch_dbus(respond_uris=["file:///tmp/uf.json"])
        pd.get_open_file_name(mock.Mock(), "Import", "/tmp", "JSON Files (*.json)")
        method, parent_window, title, options = _FakeInterface.last_call
        self.assertEqual(method, "OpenFile")
        self.assertEqual(parent_window, "")
        self.assertEqual(options["multiple"], False)
        self.assertEqual(options["filters"], [("JSON Files", [(0, "*.json")])])
        self.assertEqual(bytes(options["current_folder"]), b"/tmp\x00")

    def test_savefile_signature(self):
        pd = self._patch_dbus(respond_uris=["file:///tmp/out.json"])
        result = pd.get_save_file_name(mock.Mock(), "Export", "/tmp/in.json", "JSON Files (*.json)")
        self.assertEqual(result, "/tmp/out.json")
        method, parent_window, title, options = _FakeInterface.last_call
        self.assertEqual(method, "SaveFile")
        self.assertEqual(parent_window, "")
        self.assertEqual(options["current_name"], "in.json")
        self.assertEqual(options["filters"], [("JSON Files", [(0, "*.json")])])
        self.assertEqual(bytes(options["current_folder"]), b"/tmp\x00")

    def test_current_folder_omitted_when_dir_missing(self):
        pd = self._patch_dbus(respond_uris=["file:///tmp/uf.json"])
        pd.get_open_file_name(mock.Mock(), "Import", "/no/such/dir", "JSON Files (*.json)")
        options = _FakeInterface.last_call[3]
        self.assertNotIn("current_folder", options)

    def test_openfile_handles_qdbusobjectpath_reply(self):
        """Portal request handle arrives as a QDBusObjectPath, not a str."""
        pd = self._patch_dbus(respond_uris=["file:///tmp"])
        object_reply = _FakeReply(_FakeObjectPath("/org/freedesktop/portal/desktop/request/1_42/tok"))

        def call_with_object_path(method, parent_window, title, options):
            from PyQt6.QtCore import QTimer

            _FakeInterface.last_call = (method, parent_window, title, dict(options))
            QTimer.singleShot(0, _FakeInterface.fire)
            return object_reply

        with mock.patch.object(_FakeInterface, "call", side_effect=call_with_object_path):
            result = pd.get_existing_directory(mock.Mock(), "Pick", "/tmp")
        self.assertEqual(result, "/tmp")
        method, parent_window, _title, _options = _FakeInterface.last_call
        self.assertEqual(method, "OpenFile")
        self.assertEqual(parent_window, "")

    def test_user_cancel_returns_empty_without_fallback_dialog(self):
        """Cancel (Response code 1 → []) must NOT open a second (Qt) dialog."""
        pd = self._patch_dbus(respond_uris=None)  # None here = cancel code 1
        with mock.patch.object(pd.QFileDialog, "getExistingDirectory") as qt_fallback:
            result = pd.get_existing_directory(mock.Mock(), "Pick", "/tmp")
        self.assertEqual(result, "")
        qt_fallback.assert_not_called()

    def test_portal_unreachable_falls_back(self):
        import core.portal_dialogs as pd

        with mock.patch.object(pd, "portal_available", return_value=False), mock.patch.object(
            pd.QFileDialog, "getExistingDirectory", return_value="/tmp/qt-dir"
        ) as qt_fallback:
            result = pd.get_existing_directory(mock.Mock(), "Pick", "/tmp")
        self.assertEqual(result, "/tmp/qt-dir")
        qt_fallback.assert_called_once()

    def test_portal_timeout_falls_back(self):
        pd = self._patch_dbus(respond_uris=None)
        # Make the reply unusable → _run_portal_request returns None → fallback.
        with mock.patch.object(_FakeInterface, "call", return_value=_FakeReply(None)):
            with mock.patch.object(pd.QFileDialog, "getOpenFileName", return_value=("/tmp/qt.json", "")) as fb:
                result = pd.get_open_file_name(mock.Mock(), "Import", "/tmp", "JSON Files (*.json)")
        self.assertEqual(result, "/tmp/qt.json")
        fb.assert_called_once()


# ─────────────────────── config isolation (subprocess) ───────────────────────

class ConfigIsolationTests(unittest.TestCase):
    def test_config_dir_override(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "import core.settings as s, core.session as sess, core.workspace as w; "
            "print(s.SETTINGS_DIR, sess.SESSION_FILE, w.WorkspaceManager.WORKSPACE_DIR)"
            % SRC
        )
        env = dict(os.environ, ULTRAFINDER_CONFIG_DIR="/tmp/uf-iso-cfg")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("/tmp/uf-iso-cfg", out.stdout)
        self.assertIn("/tmp/uf-iso-cfg/workspaces", out.stdout)

    def test_default_paths_without_override(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "import os, core.settings as s; print(s.SETTINGS_DIR)" % SRC
        )
        env = {k: v for k, v in os.environ.items() if k != "ULTRAFINDER_CONFIG_DIR"}
        env.setdefault("HOME", os.environ.get("HOME", "/tmp"))
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn(".config/ultrafinder", out.stdout)


# ─────────────────────────── Qt window behavior ───────────────────────────

class WindowBehaviorTests(unittest.TestCase):
    """Offscreen Qt: chrome modes, drops, zoom via REAL shortcut events."""

    @classmethod
    def setUpClass(cls):
        from PyQt6.QtCore import QMimeData, QPointF, QUrl  # noqa: F401
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])
        os.environ.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
        os.environ.pop("XDG_CURRENT_DESKTOP", None)
        import app as appmod

        cls.appmod = appmod

    def _make_window(self, compositor=False):
        if compositor:
            os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = "test"
        try:
            win = self.appmod.UltraFinderApp()
        finally:
            os.environ.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
        win.show()
        self.app.processEvents()
        self.addCleanup(win.close)
        self.addCleanup(self.app.processEvents)
        return win

    def _keep_alive(self):
        if not hasattr(self, "_alive"):
            self._alive = []
        return self._alive

    def _make_drop(self, urls, text=None):
        from PyQt6.QtCore import QMimeData, QPointF, Qt, QUrl
        from PyQt6.QtGui import QDragEnterEvent, QDropEvent

        mime = QMimeData()
        if urls:
            mime.setUrls([QUrl.fromLocalFile(u) for u in urls])
        if text:
            mime.setText(text)
        pos = QPointF(10.0, 10.0)
        enter = QDragEnterEvent(pos, Qt.DropAction.CopyAction, mime,
                                Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        drop = QDropEvent(pos, Qt.DropAction.CopyAction, mime,
                          Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        # PyQt does not keep the Python-side mime alive inside the events.
        self._keep_alive().extend([mime, enter, drop])
        return enter, drop

    # ── chrome ──

    def test_app_chrome_mode(self):
        win = self._make_window()
        self.assertEqual(win._chrome_mode, "app")
        self.assertEqual(win.shadow_frame.layout().contentsMargins().left(), 18)
        self.assertTrue(win.shadow_frame._shadow_enabled)
        self.assertTrue(win.container._mask_enabled)
        self.assertEqual(win._grab_margin(), 24)

    def test_compositor_chrome_mode(self):
        win = self._make_window(compositor=True)
        self.assertEqual(win._chrome_mode, "compositor")
        self.assertEqual(win.shadow_frame.layout().contentsMargins().left(), 0)
        self.assertFalse(win.shadow_frame._shadow_enabled)
        self.assertFalse(win.container._mask_enabled)
        self.assertEqual(win._grab_margin(), 6)

    def test_zoom_scales_the_stylesheet(self):
        """Zoom must change the STYLESHEET px sizes — the QSS beats the app
        font, so the old app-font-only zoom had no visible effect."""
        import re

        from PyQt6.QtWidgets import QApplication

        app = QApplication.instance()
        win = self._make_window()
        before = app.styleSheet()
        win._zoom_level = 2
        win._apply_zoom()
        after = app.styleSheet()
        self.assertNotEqual(before, after)
        self.assertIn("font-size: 15px", after)  # 13px base + 2 zoom steps
        win._zoom_level = 0
        win._apply_zoom()
        self.assertIn("font-size: 13px", app.styleSheet())  # reset restores

    def test_window_geometry_and_id(self):
        win = self._make_window()
        self.assertEqual((win.width(), win.height()), (1600, 900))
        self.assertTrue(win.minimumWidth() <= 1600 and win.minimumHeight() <= 900)
        self.assertTrue(bool(win.windowFlags() & __import__("PyQt6.QtCore", fromlist=["Qt"]).Qt.WindowType.FramelessWindowHint))
        self.assertTrue(win.acceptDrops())
        self.assertEqual(win.panel_radius, 20)
        with open(os.path.join(REPO, "src", "main.py")) as f:
            main_src = f.read()
        self.assertIn('setDesktopFileName("ultrafinder")', main_src)

    # ── drop semantics ──

    def test_folder_drop_navigates_without_file_operations(self):
        win = self._make_window()
        testdir = tempfile.mkdtemp(prefix="uf-drop-dir-")
        with open(os.path.join(testdir, "note.txt"), "w") as f:
            f.write("hi")
        before = sorted(os.listdir(testdir))
        enter, drop = self._make_drop([testdir])
        win.dragEnterEvent(enter)
        self.assertTrue(enter.isAccepted())
        win.dropEvent(drop)
        self.app.processEvents()
        self.assertEqual(win.panel1.current_path(), testdir)
        self.assertEqual(sorted(os.listdir(testdir)), before)  # nothing copied/moved

    def test_file_drop_selects_in_parent(self):
        win = self._make_window()
        testdir = tempfile.mkdtemp(prefix="uf-drop-file-")
        filepath = os.path.join(testdir, "note.txt")
        with open(filepath, "w") as f:
            f.write("hi")
        enter, drop = self._make_drop([filepath])
        win.dropEvent(drop)
        self.app.processEvents()
        self.assertEqual(win.panel1.current_path(), testdir)

    def test_non_url_drop_ignored(self):
        win = self._make_window()
        enter, drop = self._make_drop([], text="just text")
        win.dropEvent(drop)
        self.assertFalse(drop.isAccepted())

    # ── zoom via REAL Qt shortcut events ──

    def _all_shortcut_sequences(self, win):

        seqs = []
        for a in win.menu_bar.actions():
            menu = a.menu()
            if menu:
                for act in menu.actions():
                    if not act.isSeparator() and act.menu() is None:
                        s = act.shortcut().toString()
                        if s:
                            seqs.append(s)
        for act in win.actions():
            s = act.shortcut().toString()
            if s:
                seqs.append(s)
        return seqs

    def test_zoom_shortcut_sequences_unique(self):
        win = self._make_window()
        seqs = self._all_shortcut_sequences(win)
        self.assertEqual(len(seqs), len(set(seqs)), f"duplicate shortcut sequences: {seqs}")
        for required in ("Ctrl+=", "Ctrl+-", "Ctrl+0"):
            self.assertIn(required, seqs)

    def _press(self, win, key, modifier):
        from PyQt6.QtTest import QTest

        win.activateWindow()
        self.app.processEvents()
        QTest.keyClick(win, key, modifier)

    def test_real_shortcut_single_step_zoom(self):
        from PyQt6.QtCore import Qt

        win = self._make_window()
        win._zoom_reset()
        level = win._zoom_level

        self._press(win, Qt.Key.Key_Equal, Qt.KeyboardModifier.ControlModifier)  # Ctrl+=
        self.assertEqual(win._zoom_level, level + 1, "one Ctrl+= must zoom exactly one step")

        self._press(win, Qt.Key.Key_Plus, Qt.KeyboardModifier.ControlModifier)  # Ctrl++
        self.assertEqual(win._zoom_level, level + 2, "Ctrl++ must add exactly one step")

        self._press(win, Qt.Key.Key_Minus, Qt.KeyboardModifier.ControlModifier)  # Ctrl+-
        self.assertEqual(win._zoom_level, level + 1, "one Ctrl+- must undo exactly one step")

        self._press(win, Qt.Key.Key_0, Qt.KeyboardModifier.ControlModifier)  # Ctrl+0
        self.assertEqual(win._zoom_level, 0, "Ctrl+0 must reset to 0")

    def test_zoom_clamps(self):
        win = self._make_window()
        win._zoom_reset()
        for _ in range(30):
            win._zoom_in()
        self.assertLessEqual(win._zoom_level, 10)
        for _ in range(30):
            win._zoom_out()
        self.assertGreaterEqual(win._zoom_level, -5)
        win._zoom_reset()
        self.assertEqual(win._zoom_level, 0)

    # ── resize fallback (offscreen declines system resize) ──

    def test_manual_resize_fallback_when_system_resize_declined(self):
        from PyQt6.QtCore import QPoint, Qt
        from PyQt6.QtTest import QTest

        win = self._make_window()
        self.assertFalse(win._start_system_resize("right"))  # offscreen declines
        QTest.mousePress(win, Qt.MouseButton.LeftButton, pos=QPoint(win.width() - 2, win.height() // 2))
        self.assertEqual(win._resize_edge, "right")
        QTest.mouseMove(win, QPoint(win.width() + 40, win.height() // 2))
        self.app.processEvents()
        self.assertGreaterEqual(win.width(), 1600)  # grew by the 40px drag
        QTest.mouseRelease(win, Qt.MouseButton.LeftButton, pos=QPoint(win.width() - 2, win.height() // 2))
        self.assertIsNone(win._resize_edge)

    # ── title bar wiring ──

    def test_titlebar_routes_to_hyprland_in_compositor_mode(self):
        import inspect

        win = self._make_window(compositor=True)
        src = inspect.getsource(type(win.title_bar)._on_minimize)
        self.assertIn("hyprland_window", src)
        self.assertIn("showMinimized", src)  # Qt remains the fallback
        src = inspect.getsource(type(win.title_bar)._on_maximize)
        self.assertIn("toggle_maximize", src)


# ─────────────────────────── tab bar click (QPointF regression) ───────────────────────────

class TabBarMouseTests(unittest.TestCase):
    """PyQt6 strictness regression: QTabBar.tabAt takes QPoint while
    event.position() is QPointF — a bare pass crashed (SIGABRT) on click."""

    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])
        os.environ.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
        os.environ.pop("XDG_CURRENT_DESKTOP", None)
        import app as appmod

        cls.appmod = appmod

    def test_tab_click_does_not_abort(self):
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest

        win = self.appmod.UltraFinderApp()
        win.show()
        self.app.processEvents()
        self.addCleanup(win.close)
        self.addCleanup(self.app.processEvents)
        bar = win.panel1.tab_bar
        self.assertGreater(bar.count(), 0)
        rect = bar.tabRect(bar.count() - 1)
        QTest.mouseClick(bar, Qt.MouseButton.LeftButton, pos=rect.center())
        self.assertGreaterEqual(bar.currentIndex(), 0)


if __name__ == "__main__":
    unittest.main()
