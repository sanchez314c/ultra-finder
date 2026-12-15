# IMPLEMENT.md — Omarchy Native Wayland Port (window-fix doctrine, Qt edition)

Discussion → decision → implementation log. Doctrine source:
the WINDOW-FIX-MASTER-PROMPT.md checklist (Electron doctrine),
adapted to PyQt6 for this repo. Scope: this repo only; no desktop config
changes, no commits, no board edits (owner does live verification + commits).

## REVIEW ROUND (2026-12-13, post-review directives)

1. **Launcher made non-destructive.** The intermediate fix's `rm -rf .venv venv`
   is gone. Order now: healthy `.venv` → healthy `venv` → `.venv-fresh`
   (created if not already healthy). Existing environments are NEVER deleted;
   the interpreter is invoked by explicit path (`"$PY" src/main.py`), never via
   `source activate`. Health = `PyQt6.QtWidgets` AND `PIL` importable.
   Sandbox-verified: staged dead-symlink `.venv` stayed in place, `.venv-fresh`
   built, stub app ran, exit 0.
2. **Min/max routed through the desktop.** Qt showMinimized/showMaximized are
   suppressed on Omarchy/Hyprland for this window, so compositor mode now uses
   `core/hyprland_window.py` — mirrors meta-mover's HyprlandWindowControls:
   window located by PID+class in `hyprctl clients -j` (in-process Ctrl+N
   windows disambiguated by geometry when unambiguous, else first match);
   minimize: omarchy script → Lua `hl.dsp.window.move` → `movetoworkspacesilent`;
   maximize/restore: Lua `hl.dsp.window.fullscreen` toggle → focus +
   `fullscreen 1`; every failure falls back to the Qt calls (non-Hyprland
   desktops keep Qt directly). Tested with fake exec fixtures (no live launch).
3. **Zoom audit.** Sequences: menu Ctrl+= (in) / Ctrl+- (out) / Ctrl+0 (reset)
   + window action Ctrl++ — each sequence maps to exactly ONE action (no
   duplicate; a known double-fire shortcut pattern cannot recur). Confirmed by
   real QTest key events: each press moves exactly one step; Ctrl+0 resets.
4. **Portal request signatures + cancellation.** OpenFile/SaveFile called as
   `(parent_window: s, options: a{sv})` returning an object path; Response is
   `(u a{sv})` with `uris`. handle_token subscribed BEFORE the request. Cancel
   (code 1) now returns "" WITHOUT re-opening a fallback dialog; only an
   unreachable/timed-out portal falls back to QFileDialog. Regression tests
   drive the full QtDBus path with fakes.
5. **Durable tests.** `tests/test_window_fix.py` + `tests/__init__.py`,
   stdlib unittest + unittest.mock only (no framework added), 36 tests, run
   with `.venv/bin/python -m unittest discover -s tests` (offscreen +
   isolated config; Qt classes share one QApplication).

## Original round (2026-12-13)

## Decision: how the Electron checklist maps to Qt

| Doctrine (Electron) | Qt port (this repo) | Status |
|---|---|---|
| Electron 45 / Chromium scaling fix | N/A — Qt 6.12 renders natively, no Chromium layer | n/a |
| Frameless + transparent, desktop-detected chrome | Already frameless+translucent; chrome mode added via `core/desktop.py`: compositor (Hyprland) vs app | done |
| Compositor mode: window IS the panel | `shadow_frame.set_shadow_enabled(False)`, outer margins 0, container mask off; compositor rounds at panel radius 20 | done |
| App mode: 40px margin + painted shadow + strips | Kept the app's own 18px margin + 4-layer painted shadow (existing design system); 8-way grab zones repositioned onto the visible panel edge | done |
| Min/max via hyprctl (Electron no-ops) | Not needed: Qt `showMinimized`/`showMaximized` are compositor ops on Wayland; native calls kept | done |
| Close stays app-side | `title_bar.close_btn → parent.close()` (unchanged) | done |
| Keyboard zoom Ctrl+= / Ctrl+- / Ctrl+0 on every surface | Already present (app font zoom — one setting covers main window, panels, terminal, dialogs); kept | pre-existing |
| File picker via portal (Folio) | `core/portal_dialogs.py`: org.freedesktop.portal.FileChooser via QtDBus, subscribe-before-call, QFileDialog fallback; wired into Drop Stack, Folder Sync, Settings import/export | done |
| Drag-and-drop loads path, never navigates away | Window-level `dragEnterEvent`/`dragMoveEvent`/`dropEvent`: folder → `panel.navigate_to`, file → parent + `_auto_select_item`; CopyAction always proposed; zero file operations on drop | done |
| Unique app id / window class | `app.setDesktopFileName("ultrafinder")` → app_id + WM_CLASS `ultrafinder` | done |
| Default size 1600x900 | `UltraFinderApp.resize(1600, 900)`; min 1000x650 fits inside | done |
| Native Wayland move/resize | `startSystemMove`/`startSystemResize` (xdg_toplevel protocols) with manual fallback; replaces client-side `move()`/`setGeometry()` math that is a no-op on Wayland | done |
| Real source launcher | `run-source-linux.sh` venv health check + self-heal (dead interpreter symlinks were the launcher-killer) | done |

## Key findings

1. The `.venv` in the repo was created from `miniconda3/bin/python3` at a
   since-removed location; after miniconda removal every venv python
   symlink was dead, so the launcher died silently at `python3 src/main.py`.
2. Qt on Wayland forbids client-side window placement: `QWidget.move()` and
   `setGeometry()` are ignored. The old manual drag/resize math therefore did
   nothing on native Wayland; `QWindow.startSystemMove/Resize` is the correct
   protocol path on both Wayland and most X11 WMs.
3. Offscreen probe segfault lesson: PyQt does not keep the QMimeData passed to
   a hand-constructed QDropEvent alive — test harnesses must hold a reference.
   Real Qt delivery always provides valid mimeData inside handlers.
4. 5 pre-existing ruff F841s (themes.py x3, context_menu.py, sidebar.py) are
   out of scope and left untouched.

## Test isolation

`ULTRAFINDER_CONFIG_DIR=<dir>` (read by `core/settings.py`, `core/session.py`,
`core/workspace.py`) redirects all config/session/workspace files. Probe runs
use `QT_QPA_PLATFORM=offscreen` + this override; nothing touches the real
`~/.config/ultrafinder` (verified absent before and after runs).

## Verification status

- Automated: 47/47 offscreen probe checks (see CHANGELOG for the list).
- Launcher: broken-venv staged → auto-rebuild → app boot → clean shutdown, all
  offscreen with isolated config.
- NOT verified here (owner runs live per doctrine §7): on-screen look on the
  AOC, real Folio portal dialog appearance, live min/max/zoom via wtype,
  Hyprland window-rule sizing (rule addition is a desktop config change and was
  NOT made — owner adds `class = ^ultrafinder$` to the compositor-chrome list
  in `~/.config/hypr/hyprland.lua` if desired, rounding 20, border 0, no_bar).

## Completion round (2026-12-15 repo-prep pass)

The uncommitted window-fix work was verified, extended with the wave-2 power
tools (search_engine, search_dialog, trash_undo, archive_ops, git_status,
dir_size — see CHANGELOG), and hardened per the 2026-12-15 review: wedged
worker keep-alive, async git badge, portal owner parking, archive preview
gating, undo/redo error handling, portal browse in the search dialog, undo
recording for renames, and the missing tar-family suffixes. Private workspace
references in this log were scrubbed for publication.
tests/test_window_fix.py carries 38 tests; the whole suite runs 149/149
offscreen with isolated config.

## Files

New: `src/core/desktop.py`, `src/core/portal_dialogs.py`, this file.
Modified: `src/main.py`, `src/app.py`, `src/widgets/title_bar.py`,
`src/widgets/drop_stack.py`, `src/core/settings.py`, `src/core/session.py`,
`src/core/workspace.py`, `src/dialogs/folder_sync_dialog.py`,
`src/dialogs/settings_dialog.py`, `run-source-linux.sh`, `CHANGELOG.md`.
Backups: `<file>.backup.20261213_163731` next to each original.
