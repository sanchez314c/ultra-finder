"""XDG desktop portal file dialogs (Folio on Omarchy) with QFileDialog fallback.

User-visible behavior per the window-fix doctrine: every file/folder picker in
the app opens through the system portal (org.freedesktop.portal.FileChooser),
never a toolkit-drawn dialog, when a portal is available. If the portal is
absent, times out, errors, or is cancelled we fall back to QFileDialog so the
app never loses picking ability (e.g. offscreen/headless test runs).

These helpers NEVER copy or move anything — they only return a path.
"""

import os
import re
import uuid

from PyQt6.QtCore import QByteArray, QEventLoop, QObject, QTimer, QUrl, pyqtSlot
from PyQt6.QtWidgets import QFileDialog

_PORTAL_SERVICE = "org.freedesktop.portal.Desktop"
_PORTAL_PATH = "/org/freedesktop/portal/desktop"
_PORTAL_IFACE = "org.freedesktop.portal.FileChooser"
_RESPONSE_TIMEOUT_MS = 120_000


def _owner_deleted(owner) -> bool:
    """True when the owner widget's C++ object is already destroyed."""
    try:
        from PyQt6 import sip

        return sip.isdeleted(owner)
    except Exception:
        return False


def portal_available() -> bool:
    """True when org.freedesktop.portal.Desktop is registered on the session bus."""
    try:
        from PyQt6.QtDBus import QDBusConnection

        bus = QDBusConnection.sessionBus()
        if not bus.isConnected():
            return False
        return bool(bus.interface().isServiceRegistered(_PORTAL_SERVICE).value())
    except Exception:
        return False


def _filters_from_qss_filter(filt: str | None) -> list:
    """Map a Qt filter string 'JSON Files (*.json)' to portal [(name, [(0, '*.json')])]."""
    if not filt:
        return []
    filters = []
    for chunk in filt.split(";;"):
        m = re.match(r"(.*?)\((.*?)\)", chunk)
        if not m:
            continue
        name = m.group(1).strip() or "Files"
        patterns = [p.strip() for p in m.group(2).split() if p.strip()]
        if patterns:
            filters.append((name, [(0, p) for p in patterns]))
    return filters


def _local_path(uri: str) -> str:
    if uri.startswith("file://"):
        return QUrl(uri).toLocalFile()
    return uri


class _PortalResponseReceiver(QObject):
    """QObject slot receiver for the portal Request.Response signal.

    PyQt6 requires signal receivers to be pyqtSlot-decorated methods of a
    QObject; a bare function makes QDBusConnection.connect raise TypeError.
    Typing the results arg as QVariantMap makes QtDBus demarshal the D-Bus
    a{sv} dict into a plain Python dict before the slot is called.
    """

    def __init__(self, on_response):
        super().__init__()
        self._on_response = on_response

    @pyqtSlot(int, "QVariantMap")
    def onResponse(self, code: int, results):
        self._on_response(code, results)


def _add_current_folder(options: dict, directory: str | None) -> dict:
    """Set the portal current_folder option when the directory exists.

    The portal spec types current_folder as 'ay' — a bytestring holding the
    path WITH its trailing NUL — which QtDBus marshals via QByteArray.
    """
    if directory and os.path.isdir(directory):
        options["current_folder"] = QByteArray(directory.encode("utf-8") + b"\x00")
    return options


def _run_portal_request(method: str, title: str, options: dict, owner=None) -> list[str] | None:
    """Invoke a FileChooser method and wait for its Response signal.

    The FileChooser D-Bus signature is (parent_window: str, title: str,
    options: dict); we pass parent_window="" (parentless portal dialog).
    Returns the response uris, [] on cancel/close, or None when the portal
    could not be used at all (caller falls back). Subscribes to the Request
    object BEFORE calling (handle path derives from our own handle_token),
    which closes the response race documented in the portal spec.
    """
    from PyQt6.QtDBus import QDBusConnection, QDBusInterface

    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        return None
    iface = QDBusInterface(_PORTAL_SERVICE, _PORTAL_PATH, _PORTAL_IFACE, bus)
    if not iface.isValid():
        return None

    token = uuid.uuid4().hex[:16]
    options = dict(options)
    options["handle_token"] = token

    # SENDER in the handle path is the unique bus name with leading ':' dropped
    # and dots replaced by underscores (portal spec). PyQt6 exposes it as an
    # attribute (string), not a method.
    sender = getattr(bus, "baseService", "")
    if callable(sender):
        sender = sender()
    sender = sender or ""
    handle = f"/org/freedesktop/portal/desktop/request/{sender.lstrip(':').replace('.', '_')}/{token}"

    loop = QEventLoop()
    state: dict = {"done": False, "uris": None}

    def on_response(code: int, results):
        state["done"] = True
        uris = results.get("uris", []) if isinstance(results, dict) else []
        state["uris"] = [str(u) for u in uris] if code == 0 else []
        loop.quit()

    # PyQt6 strictness: QDBusConnection.connect refuses plain callables — the
    # receiver must be a pyqtSlot-decorated method of a QObject (crash: the
    # bare function raised TypeError inside mousePressEvent and Qt aborted).
    # Keep the receiver alive for the whole request (local ref through exec).
    receiver = _PortalResponseReceiver(on_response)

    # Subscribe first — the Response may arrive before OpenFile even returns.
    bus.connect("", handle, "org.freedesktop.portal.Request", "Response", receiver.onResponse)

    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(_RESPONSE_TIMEOUT_MS)

    reply = iface.call(method, "", title or "UltraFinder", options)
    ok = False
    if reply.errorName() == "" and reply.arguments():
        arg = reply.arguments()[0]
        # QtDBus hands the request handle back as a QDBusObjectPath, not a str.
        handle_path = arg.path() if callable(getattr(arg, "path", None)) else str(arg)
        ok = isinstance(handle_path, str) and handle_path.startswith(
            "/org/freedesktop/portal/desktop/request/"
        )
    if not ok:
        loop.quit()
        bus.disconnect("", handle, "org.freedesktop.portal.Request", "Response", receiver.onResponse)
        return None

    # Park the owner while the nested loop spins, so the user cannot stack a
    # second picker or close the window mid-request. The isdeleted guard
    # keeps teardown safe if the owner was destroyed anyway.
    guard_owner = owner is not None and not _owner_deleted(owner)
    if guard_owner:
        owner.setEnabled(False)
    try:
        loop.exec()
    finally:
        if guard_owner and not _owner_deleted(owner):
            owner.setEnabled(True)
    try:
        bus.disconnect("", handle, "org.freedesktop.portal.Request", "Response", receiver.onResponse)
    except Exception:
        pass
    if not state["done"]:
        return None  # timeout/portal failure → caller falls back
    return state["uris"]


def get_existing_directory(parent, caption: str, default_dir: str | None = None) -> str:
    """Pick ONE existing directory via the portal; QFileDialog fallback.

    Portal answered with [] (user cancelled) → return "" WITHOUT falling back
    (a second dialog after cancel is a bug). Only None (portal unreachable or
    timed out) falls back to QFileDialog.
    """
    default_dir = default_dir or os.path.expanduser("~")
    if portal_available():
        opts: dict = {"directory": True, "multiple": False}
        _add_current_folder(opts, default_dir)
        uris = _run_portal_request("OpenFile", caption, opts, owner=parent)
        if uris is not None:
            if uris:
                path = _local_path(uris[0])
                if os.path.isdir(path):
                    return path
            return ""
    return QFileDialog.getExistingDirectory(parent, caption, default_dir)


def get_open_file_name(parent, caption: str, default_dir: str | None = None, filt: str | None = None) -> str:
    """Pick ONE existing file via the portal; same cancel/fallback contract."""
    default_dir = default_dir or os.path.expanduser("~")
    if portal_available():
        opts: dict = {"multiple": False}
        _add_current_folder(opts, default_dir)
        filters = _filters_from_qss_filter(filt)
        if filters:
            opts["filters"] = filters
        uris = _run_portal_request("OpenFile", caption, opts, owner=parent)
        if uris is not None:
            if uris:
                path = _local_path(uris[0])
                if os.path.isfile(path):
                    return path
            return ""
    filepath, _ = QFileDialog.getOpenFileName(parent, caption, default_dir, filt or "")
    return filepath


def get_save_file_name(parent, caption: str, default_path: str | None = None, filt: str | None = None) -> str:
    """Pick a save destination via the portal; same cancel/fallback contract."""
    if portal_available():
        opts: dict = {}
        if default_path:
            opts["current_name"] = os.path.basename(default_path)
            _add_current_folder(opts, os.path.dirname(os.path.abspath(default_path)))
        filters = _filters_from_qss_filter(filt)
        if filters:
            opts["filters"] = filters
        uris = _run_portal_request("SaveFile", caption, opts, owner=parent)
        if uris is not None:
            if uris:
                return _local_path(uris[0])
            return ""
    filepath, _ = QFileDialog.getSaveFileName(parent, caption, default_path or "", filt or "")
    return filepath
