"""Hyprland window controls — PID+class targeted Omarchy minimize and
maximize/restore per the window-fix checklist.

Qt's showMinimized()/showMaximized() are suppressed on this desktop (Hyprland
has no minimize; Omarchy suppresses app maximize requests), so the window
buttons send the same commands the desktop's own title bar uses, addressed to
THIS window: the client is located in `hyprctl clients -j` by process PID AND
app class (never by focus, which the checklist forbids — other sessions may
hold focus). Mirrors the proven meta-mover reference (HyprlandWindowControls.ts),
adapted to Qt/subprocess. Only used when chrome detection reports Hyprland;
Qt calls remain the fallback elsewhere.

exec_fn indirection exists purely for durable regression tests (stdlib):
tests inject a fake exec and never touch the real compositor.
"""

import json
import os
import subprocess

APP_CLASS = "ultrafinder"  # must match QApplication.desktopFileName in src/main.py


def _exec(file: str, args: list[str], timeout: float = 5.0) -> str:
    """Run a compositor command, return stdout; raise on failure."""
    result = subprocess.run(
        [file, *args], capture_output=True, text=True, timeout=timeout, check=False
    )
    if result.returncode != 0:
        raise RuntimeError(f"{file} {' '.join(args)} failed: {result.stderr.strip()[:200]}")
    return result.stdout


def own_window_address(pid: int | None = None, app_class: str = APP_CLASS, exec_fn=_exec) -> str | None:
    """Return this process's window address from hyprctl, matched by PID AND
    class (checklist: PID+class targeted, never focus-dependent).

    Multiple same-PID windows (Ctrl+N opens in-process windows) are resolved
    by geometry when unambiguous, else the first match. None = not found →
    caller falls back to Qt calls.
    """
    pid = os.getpid() if pid is None else pid
    try:
        clients = json.loads(exec_fn("hyprctl", ["clients", "-j"]))
    except (ValueError, TypeError, RuntimeError, OSError):
        return None
    candidates = [
        c
        for c in clients
        if isinstance(c, dict)
        and c.get("pid") == pid
        and c.get("class") == app_class
        and isinstance(c.get("address"), str)
    ]
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]["address"]
    # Disambiguate multiple same-PID windows by mapped geometry (logical px,
    # same coordinate space Qt reports on Wayland); first match if unclear.
    try:
        from PyQt6.QtWidgets import QApplication

        win = QApplication.activeWindow()
        if win is not None and win.windowHandle() is not None:
            g = win.frameGeometry()
            exact = [
                c
                for c in candidates
                if isinstance(c.get("at"), list)
                and len(c["at"]) == 2
                and isinstance(c.get("size"), list)
                and len(c["size"]) == 2
                and c["at"][0] == g.x()
                and c["at"][1] == g.y()
                and c["size"][0] == g.width()
                and c["size"][1] == g.height()
            ]
            if len(exact) == 1:
                return exact[0]["address"]
    except Exception:
        pass
    return candidates[0]["address"]


def _dispatch(command: str, exec_fn=_exec) -> str:
    return exec_fn("hyprctl", ["dispatch", command]).strip()


def minimize(pid: int | None = None, app_class: str = APP_CLASS, exec_fn=_exec) -> bool:
    """Park THIS window where Omarchy's dock can bring it back.

    Order per checklist: omarchy-hyprland-window-minimize <address> →
    Lua dispatcher hl.dsp.window.move special:minimized →
    classic movetoworkspacesilent. False = every compositor path failed →
    caller falls back to Qt.
    """
    address = own_window_address(pid, app_class, exec_fn)
    if not address:
        return False
    try:
        exec_fn("omarchy-hyprland-window-minimize", [address])
        return True
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        pass
    try:
        if (
            _dispatch(
                f'hl.dsp.window.move({{ workspace = "special:minimized", follow = false, window = "address:{address}" }})',
                exec_fn,
            )
            == "ok"
        ):
            return True
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        pass
    try:
        return (
            _dispatch(f"movetoworkspacesilent special:minimized,address:{address}", exec_fn) == "ok"
        )
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        return False


def toggle_maximize(pid: int | None = None, app_class: str = APP_CLASS, exec_fn=_exec) -> bool:
    """Maximize/restore THIS window via the Omarchy Lua dispatcher toggle.

    Order per checklist: hl.dsp.window.fullscreen({mode="maximized",
    action="toggle", window=address}) → focus + classic fullscreen 1.
    False = compositor paths failed → caller falls back to Qt.
    """
    address = own_window_address(pid, app_class, exec_fn)
    if not address:
        return False
    try:
        if (
            _dispatch(
                f'hl.dsp.window.fullscreen({{ mode = "maximized", action = "toggle", window = "address:{address}" }})',
                exec_fn,
            )
            == "ok"
        ):
            return True
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        pass
    # Hyprland before the Lua config API: focus the window, then classic.
    try:
        exec_fn("hyprctl", ["dispatch", "focuswindow", f"address:{address}"])
        return _dispatch("fullscreen 1", exec_fn) == "ok"
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        return False


def hyprland_available(exec_fn=_exec) -> bool:
    """Cheap probe: does hyprctl answer? (compositor mode guard)."""
    try:
        return "ok" in exec_fn("hyprctl", ["version"]).lower()
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        return False
