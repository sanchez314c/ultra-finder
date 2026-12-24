# UltraFinder Changelog

## v1.0.0 — Compositor Shadow + PyQt6 Strictness Fixes (2026-12-24)

### Fixed
- **Compositor shadow on Hyprland** (`core/desktop.py`): the self-installed
  chrome rule now sets `no_shadow = false`. Omarchy's looknfeel catch-all
  (`o.window(".*", { no_shadow = true })`) killed the drop shadow for every
  window that didn't explicitly re-enable it — ultrafinder rendered flat
  (rounded corners only). Verified live: rounding 20 + soft shadow.
- **Tab-click crash** (`widgets/file_panel.py`): PyQt6 strictness —
  `QTabBar.tabAt()` takes QPoint but `event.position()` returns QPointF;
  clicking a tab raised TypeError and Qt aborted (SIGABRT). Now converts
  with `.toPoint()`.
- **Portal browse crash** (`core/portal_dialogs.py`): `QDBusConnection.connect`
  refuses plain callables in PyQt6 — the portal Response receiver must be a
  pyqtSlot-decorated QObject method. Folder Sync → Browse aborted with
  TypeError before any dialog appeared. New `_PortalResponseReceiver` wires
  the signal with the results typed as QVariantMap (QtDBus demarshals the
  a{sv} dict before the slot runs); connect/disconnect sites updated.

### Tests
- Regression guards added: rule must carry `no_shadow = false`; a real
  QTest mouse click on the tab bar must not abort.
- Test hygiene: setUpClass scrubs `XDG_CURRENT_DESKTOP` too — Omarchy session
  shells export `XDG_CURRENT_DESKTOP=Hyprland`, which made desktop detection
  return 'compositor' inside app-mode tests run from a normal shell.

## v1.0.0 — Power Tools Wave 2 + Audit Hardening (2026-12-15)

### Added
- **Recursive search** (`core/search_engine.py`, `dialogs/search_dialog.py`):
  filename and content search (plain + regex, case toggle) over a root
  directory on a cancellable QThread, with per-line content matches.
  Ctrl+Shift+F opens the dialog.
- **Trash + undo/redo** (`core/trash_undo.py`): XDG-trash delete with restore,
  plus an operation stack — Ctrl+Z / Ctrl+Shift+Z undo/redo deletes; renames
  record into the stack from the context menu.
- **Archive extract/create** (`core/archive_ops.py`): list/extract/create for
  zip and the tar family with strict path-traversal protection (absolute
  paths, `..` components, drive letters, escaping symlinks and devices
  rejected). Context menu gains Extract Here / Extract To… / Compress to
  .zip / .tar.gz.
- **Git branch badge** (`core/git_status.py`): cached porcelain status per
  repo root, fetched on a daemon thread and marshalled back through a queued
  signal so a slow or wedged repo never freezes navigation (2s subprocess cap
  kept).
- **Folder sizes** (`core/dir_size.py`): bounded background recursive sizes
  with live updates in list, icon and Miller views.
- **Archive preview gating** (`widgets/preview_panel.py`): inline listing
  only for fast formats under 64 MB — .7z and .tar.zst/.tzst or huge archives
  fall back to the file icon instead of freezing the UI thread.
- Tests: search, trash, archive, git and dir-size suites, portal owner
  parking, wedged-worker keep-alive regression — 149 tests total.

### Fixed
- **Search dialog**: a wedged worker thread is parked on a module keep-alive
  list (a garbage-collected running QThread aborts the process); the browse
  button goes through the desktop portal like every other picker.
- **Portal pickers**: the owner window is disabled while the nested event
  loop waits, so pickers cannot be stacked and teardown is guarded against a
  destroyed owner.
- **Undo/redo**: RuntimeError propagation from a failed re-trash now surfaces
  as a status message instead of crashing the slot.

## v1.0.0 — Window Fix Review Round (2026-12-13, post-review)

### Fixed
- **Launcher destructiveness removed** (`run-source-linux.sh`): the previous
  fix `rm -rf`'d broken environments. The launcher now DELETES NOTHING: an
  unusable `.venv`/`venv` is left in place, a separate `.venv-fresh` is created
  and used instead, and the chosen interpreter is invoked by explicit path
  (no shell activation that a stale venv could shadow). Health check verifies
  `PyQt6.QtWidgets` AND `PIL` import, not just interpreter existence.
- **Minimize/maximize on Omarchy** (`core/hyprland_window.py`): Qt's
  showMinimized/showMaximized are suppressed on this desktop, so in compositor
  mode the title bar routes through the desktop's own controls, targeted by
  PID+class from `hyprctl clients -j` (never by focus): minimize via
  `omarchy-hyprland-window-minimize <address>` → Lua `hl.dsp.window.move`
  special:minimized → classic `movetoworkspacesilent`; maximize/restore via
  Lua `hl.dsp.window.fullscreen({mode="maximized", action="toggle"})` →
  focus + `fullscreen 1`. Qt calls remain the fallback off-Hyprland.
- **Portal cancellation** (`core/portal_dialogs.py`): a user cancel (Response
  code 1 → `[]`) now returns "" WITHOUT falling back — previously it opened a
  second (Qt) dialog after cancel. Only an unreachable/timed-out portal falls
  back. Also fixes `baseService` attribute-vs-method handling.

### Added
- **Durable regression suite** (`tests/test_window_fix.py`, stdlib
  `unittest` only — 38 tests): launcher contract (no destructive rm, no
  stale activation, explicit interpreter, PyQt6.QtWidgets+PIL checks),
  desktop detection, Hyprland controls with fake exec (PID+class targeting,
  Omarchy script, Lua + classic fallback chains), portal request signatures
  (OpenFile/SaveFile options, filters `(sa(us))`, handle_token) and
  cancellation-vs-fallback contract, config isolation via subprocess,
  offscreen window behavior (chrome modes, drop semantics without file
  operations, real QTest key events for Ctrl+=/Ctrl++/Ctrl+-/Ctrl+0 single
  step + reset, unique shortcut-sequence audit, manual resize fallback,
  Hyprland routing).

### Verified
- `python -m unittest discover -s tests` → 38/38 OK (offscreen, isolated config).
- Launcher end-to-end in a sandbox: dead-symlink `.venv` staged → left
  untouched, `.venv-fresh` created, stub app launched via explicit
  interpreter, exit 0.

## v1.0.0 — Omarchy Native Wayland Window Fix (2026-12-13)

### Fixed
- **Source launcher** (`run-source-linux.sh`): venv health check — a `.venv`
  built by a since-removed interpreter (e.g. uninstalled conda python) left
  dead `bin/python3` symlinks and the old script launched straight into
  failure. The launcher now verifies the venv python runs AND PyQt6 imports,
  rebuilds the venv automatically when broken, and fails with a clear message
  when `python3 -m venv` is unavailable. rsync hint now names pacman (Arch)
  alongside apt.
- **Native Wayland**: frameless drag now requests compositor-driven movement
  via `QWindow.startSystemMove` (xdg_toplevel.move); edge resize requests
  native interactive resize via `QWindow.startSystemResize` (xdg_toplevel.resize).
  Manual offset/geometry math kept only as fallback for platforms that decline.
- **Unique app id**: `QApplication.setDesktopFileName("ultrafinder")` — Wayland
  app_id + X11 WM_CLASS become `ultrafinder`, matchable by Hyprland window rules.
- **Desktop-detected chrome** (`core/desktop.py`): on Hyprland
  (`HYPRLAND_INSTANCE_SIGNATURE` / `XDG_CURRENT_DESKTOP`) the window IS the
  panel — zero transparent margin, painted shadow disabled, corner mask
  disabled (compositor rounds at radius 20). Everywhere else the 18px
  transparent margin + app-painted soft shadow remain.
- **Resize grabs**: app-chrome mode grab zones now straddle the visible panel
  edge (18px + 6px) instead of the invisible shadow margin; compositor mode
  grabs sit on the window edge. Correct cursors per edge/corner unchanged.
- **Default window size**: 1600x900 (16:9, matches monitors); min 1000x650 kept.

### Added
- **Window-level drag & drop**: dropping a folder from Folio/Nautilus onto the
  window navigates the active panel to it; dropping a file navigates to its
  parent and selects it. Drops always propose CopyAction and never perform any
  copy/move — file operations stay explicit (clipboard paste, Drop Stack
  Copy To/Move To buttons, Folder Sync). Non-URL drops are ignored.
- **Portal file dialogs** (`core/portal_dialogs.py`): all pickers (Drop Stack
  Copy To/Move To, Folder Sync browse, Settings import/export) go through
  org.freedesktop.portal.FileChooser (Folio on Omarchy) with automatic
  QFileDialog fallback when no portal is reachable (headless/offscreen).
- **Isolated config** (`ULTRAFINDER_CONFIG_DIR` env): settings, session and
  workspaces honor the override, enabling fully isolated test runs.

### Tests
- 47/47 offscreen probe checks pass (QT_QPA_PLATFORM=offscreen, isolated
  config dir): desktop detection, chrome modes, app id, window controls,
  zoom, resize/drag mechanisms, external drop semantics (no copy/move side
  effects), portal routing, config isolation.
- Launcher end-to-end: broken venv staged → auto-rebuilt → app boot verified
  offscreen (isolated HOME/config), clean SIGTERM shutdown.

## v1.0.0 — Documentation Standardization (2026-04-11)

### Documentation
- Relocated duplicate DOCUMENTATION_INDEX.md to archive/
- Relocated AUDIT_REPORT.md to archive/
- Relocated root PRD.md to archive/ (docs/PRD.md is canonical)
- Verified all 27 standard documentation files present
- Updated docs/README.md as primary documentation index

## v1.0.0 — Neo-Noir Glass Monitor Restyle Validation (2026-03-14 18:30)

### Fixed
- Window control buttons sized to 28px diameter (was 22px) per design system spec
- Window control spacing set to 6px gap (was 4px) per design system spec
- Window control border-radius to 14px (was 11px) to match 28px diameter
- Window control font-size to 13px (was 11px) for proper glyph visibility
- Container border-radius to 20px (was 18px) per design system spec
- Status bar version now reads from `__version__.py` dynamically (was hardcoded "v0.8.0")
- Theme engine `generate_qss()` updated to emit corrected 28px/20px values for all 9 themes

### Validated
- Neo-Noir Glass Monitor design system compliance checked against full 50+ point checklist
- Frameless floating window with translucent background and 8-layer glass composite
- Custom title bar: icon, teal app name, tagline, flat action icons, circular window controls
- About modal: frameless, glass styling, icon, version, GitHub badge, MIT license
- Status bar: dot + status + pipe + count (left), version-only in teal (right)
- Sidebar: no logo section, nav items at top, section labels uppercase
- Glass card system with layered shadows via QPainter (noise, vignette, highlight, border, glow)
- All 9 themes updated via theme engine token substitution

## v1.0.0 — Audit Remediation (2026-03-14 17:15)

### Fixed
- **CRITICAL**: Command injection in "Open With..." dialog. Now validates executable exists and uses `shlex.split()` for safe parsing.
- **HIGH**: Version mismatch across 3 files (about_dialog showed v0.4.0, main.py showed 0.8.0, pyproject.toml showed 1.0.0). Centralized to `src/__version__.py` as single source of truth, set to 1.0.0.
- **HIGH**: .trashinfo Path field not URL-encoded per freedesktop.org spec. Files with spaces/special chars now restore correctly.
- **HIGH**: Unbounded loop in copy queue collision resolution. Capped at 10,000 iterations with proper error.
- **MEDIUM**: Duplicate `_format_size()` function in 4 files. Centralized to `src/utils/__init__.py`.
- **MEDIUM**: Hardcoded colors in terminal panel and preview panel bypassing theme engine. Moved to QSS with proper object names.
- **MEDIUM**: Unused `CPUS` variable in build-linux.sh removed.
- **MEDIUM**: Singleton pattern in FileClipboard and WorkspaceManager allowed multiple instances. Added guards.
- **MEDIUM**: Redundant identical code branches in `_launch_as_admin()` collapsed.
- **MEDIUM**: Settings import_from_file missing schema validation. Added ValueError catch for malformed data.
- **LOW**: Duplicate QTimer import in file_panel.py removed.
- **LOW**: Redundant local imports in context_menu.py removed.
- **LOW**: Magic numbers in Miller column auto-width replaced with class constants.
- **LOW**: f-string without placeholders in batch_rename_dialog.py fixed.
- **LOW**: Multiple imports on one line in command_palette.py split.

### Added
- `src/__version__.py` for centralized version management
- `src/utils/__init__.py` with shared `format_size()` utility
- QSS rules for terminal panel (#terminalWidget, #terminalHeader, #terminalHeaderLabel, #terminalCloseBtn)
- QSS rules for preview panel (#previewTextContent, #previewInfoRow)

## v0.8.0 — Power Tools & Pro Features (2026-02-23 06:30)

### Added
- **rsync-Powered Smart Copy** (`src/core/copy_queue.py`) — All copy/move operations now automatically use rsync when available. Delta transfer (only changed bytes), resume interrupted transfers (`--partial`), progress reporting with per-file granularity, and preserves permissions/timestamps/symlinks. Falls back to shutil if rsync is not installed. Cross-device moves handled via rsync copy + source delete.
- **Folder Compare & Sync** (`src/dialogs/folder_sync_dialog.py`) — Full folder comparison tool with threaded scanning. Compares two directories showing IDENTICAL/MODIFIED/LEFT_ONLY/RIGHT_ONLY entries in a color-coded tree. Sync support with direction (Left→Right, Right→Left, Bidirectional newer-wins), orphan deletion option, and file count summary. Pre-populates paths from dual-pane when active. Access via Tools menu.
- **Batch Rename** (`src/dialogs/batch_rename_dialog.py`) — Multi-file rename with 5 modes in a tabbed interface:
  1. Find & Replace (plain text + regex, case sensitive toggle)
  2. Case Conversion (UPPER, lower, Title, Sentence — optional extension conversion)
  3. Numbering (configurable prefix, start number, digit padding, suffix)
  4. Prefix/Suffix addition
  5. Extension change
  Live preview tree showing old→new names with teal highlight for changes. Collision and duplicate name detection with confirmation dialog.
- **Checksum Calculator** (`src/dialogs/checksum_dialog.py`) — Compute MD5, SHA-1, SHA-256, or SHA-512 hashes for selected files. Threaded computation with progress bar. Copy individual or all checksums to clipboard (standard checksum format). Verify mode: paste an expected hash and it highlights matching/non-matching files with color coding.
- **Disk Usage Analyzer** (`src/dialogs/disk_usage_dialog.py`) — Directory size analysis with threaded recursive scan. Sorted tree showing name, size, file count, and percentage. Color-coded percentage bars via custom QStyledItemDelegate (teal < 50%, amber < 90%, red > 90%). Navigate into subdirectories via double-click. Up button and rescan support.
- **Quick Filter Bar** — Type-ahead filename filter (Ctrl+F) with glob wildcard support (`*`, `?`, `[`). Sits between toolbar and view stack. Shows visible item count. Escape to close. Filters propagate to all three views (Miller, List, Icon) via enhanced `FoldersFirstProxy.filterAcceptsRow()`.
- **Drop Stack** (`src/widgets/drop_stack.py`) — Staging area for collecting files from multiple locations before batch copy/move. Accepts drag-and-drop. Shows file count and total size. Copy To.../Move To... buttons with folder chooser. Right-click to remove individual items. Toggle via View > Drop Stack (Ctrl+Shift+S). Edit > Stage to Drop Stack (Ctrl+Shift+A) adds selected files.
- **Embedded Terminal** (`src/widgets/terminal_panel.py`) — PTY-based terminal emulator with real shell process. Toggle via View > Terminal (Ctrl+`). Syncs working directory with active file panel on navigation. Supports Ctrl+C/D/Z signals, arrow keys, tab completion, and all standard terminal shortcuts. Dark monospace styling with ANSI escape stripping.
- **Bookmark Groups** — Collapsible bookmark categories in the sidebar. Right-click to create new groups, add folders, rename, or delete. Move custom favorites into groups. Groups persist in settings with expand/collapse state. Full context menu support for group items.

### Changed
- `app.py` — Added Tools menu items for all new dialogs. Added View menu toggles for Drop Stack and Terminal. Body layout now uses vertical QSplitter for terminal panel. Drop Stack integrated into body horizontal splitter. Edit menu gains Quick Filter (Ctrl+F) and Stage to Drop Stack (Ctrl+Shift+A). Terminal cwd syncs with file panel navigation. Version bumped to 0.8.0.
- `settings.py` — Added `bookmark_groups` list to `SettingsData` with full JSON persistence.
- `sidebar.py` — Enhanced with bookmark group support: collapsible groups, context menus for group management (create, rename, delete, add folder, move from favorites), tree now uses indentation for group hierarchy.
- `folders_first_proxy.py` — Extended `filterAcceptsRow()` with name filter pattern matching (substring or fnmatch glob).
- `file_panel.py` — Added Quick Filter bar widget (QLineEdit + close button), `_show_filter_bar()`, `_hide_filter_bar()`, `_apply_name_filter()`. Added Ctrl+F to keyPressEvent. Added eventFilter for Escape key in filter input. All views gain `set_name_filter()` method.
- `miller_view.py`, `list_view.py`, `icon_view.py` — Each view gains `set_name_filter()` method that delegates to proxy. Miller propagates filter to new columns.

### New Files
- `src/core/copy_queue.py` — rsync-powered sequential copy/move queue with progress
- `src/dialogs/folder_sync_dialog.py` — Folder compare and sync dialog
- `src/dialogs/batch_rename_dialog.py` — Multi-file batch rename dialog
- `src/dialogs/checksum_dialog.py` — Checksum calculator dialog
- `src/dialogs/disk_usage_dialog.py` — Disk usage analyzer dialog
- `src/widgets/drop_stack.py` — File staging area widget
- `src/widgets/terminal_panel.py` — Embedded PTY terminal widget

## v0.7.0 — High-Fidelity Glass Effects + Adjustable Transparency (2026-02-22 23:02)

### Added
- **8-Layer Glass Composite** — RoundedContainer now renders 8 distinct visual layers, all cached as a single QPixmap for zero-cost blit:
  1. Base fill with adjustable alpha (desktop bleed-through)
  2. Noise texture (64x64 frosted grain tile, SoftLight blend)
  3. Radial vignette (center→edge ambient occlusion darkening)
  4. Inner contour shadow (4 gradient strips along all inner edges)
  5. Top specular highlight (36px band with horizontal sweep + quadratic falloff)
  6. Bottom reflection (12px mirror at 30% of top intensity)
  7. Double glass border (outer white shimmer + inner accent glow)
  8. Corner accent glow (radial gradients at all 4 corners using theme accent)
- **GlassShadowFrame** — New outer frame replaces `QGraphicsDropShadowEffect` with 4 manually painted shadow layers (ambient, drop, contact, accent glow). Painted as concentric rounded rects with decreasing alpha — no offscreen buffer means **crisper text rendering** with proper subpixel antialiasing.
- **Glass Transparency Slider** — Settings > Appearance > "Glass Transparency" (0-100%). 0% = theme default opacity, 100% = maximum see-through where desktop bleeds through the glass frame while child widgets remain fully opaque. Live preview while dragging.
- **5 Glass Tokens per Theme** — All 9 themes now carry `glass_alpha`, `glass_noise_opacity`, `glass_vignette_opacity`, `glass_highlight_opacity`, `glass_inner_shadow_opacity` tokens. Each theme is individually tuned for optimal glass depth.
- **`glass_transparency` setting** — Persisted in `~/.config/ultrafinder/settings.json` under `appearance.glass_transparency`. Signal `glass_transparency_changed` emitted on change for live updates.

### Changed
- `app.py` — Removed `QGraphicsDropShadowEffect` entirely. Outer widget replaced with `GlassShadowFrame`. `RoundedContainer` rewritten with 8-layer paint engine + QPixmap cache. Cache invalidated on resize, theme change, or transparency change. Shadow frame accent color updates per theme.
- `themes.py` — All 9 theme dictionaries extended with 5 glass composite tokens.
- `settings.py` — `AppearanceSettings` extended with `glass_transparency: float`. `Settings` class emits `glass_transparency_changed` signal.
- `settings_dialog.py` — Glass Transparency QSlider added below Window Opacity in Appearance tab. Live preview on drag.
- `main.py` — Version bumped to 0.7.0.

### Performance
- All 8 glass layers composited into a single `_glass_cache: QPixmap`. `paintEvent` = single `drawPixmap()` blit.
- Shadow layers cached in `GlassShadowFrame._shadow_cache: QPixmap`. Rebuilt only on resize or accent color change.
- Noise tile generated once at module load, reused across all instances.
- Net result: smoother resize, crisper text, multi-dimensional depth with zero per-frame overhead.

## v0.6.3 — Popular Color Themes (2026-02-22 22:39)

### Added
- **Theme Engine** (`src/core/themes.py`) — Token-based theme system generating both QPalette and QSS from color token dictionaries. All themes share the Neo-Noir Glass structural foundation (frameless window, rounded container, glass borders) with theme-specific color substitution. 9 themes total.
- **Dracula** — Purple accent (#bd93f9) on Dracula dark. Classic vampire aesthetic.
- **Nord** — Frost blue (#88c0d0) on Polar Night. Arctic color palette inspired by Nordic landscapes.
- **Gruvbox Dark** — Orange accent (#fe8019) on warm retro dark. Warm, earthy terminal classic.
- **Solarized Dark** — Cyan accent (#2aa198) on base03 dark. Ethan Schoonover's precision-engineered palette.
- **Monokai Pro** — Green accent (#a9dc76) on warm charcoal. Sublime Text's iconic theme.
- **One Dark** — Blue accent (#61afef) on Atom dark. The beloved Atom editor theme.
- **Catppuccin Mocha** — Mauve accent (#cba6f7) on warm dark. Pastel-toned community favorite.
- **Tokyo Night** — Blue accent (#7aa2f7) on storm dark. VS Code's popular Japanese nightscape theme.

### Changed
- `main.py` — Replaced hardcoded `_apply_dark_palette()` with theme engine's `build_palette()` and `generate_qss()`. CLI `--theme` now accepts all 9 theme names. Version bumped to 0.6.3.
- `app.py` — `_apply_theme()` hot-switching now uses theme engine. `RoundedContainer` gradient colors update per theme. Container colors set at startup from active theme tokens.
- `settings_dialog.py` — Theme combo box populated from `get_theme_display_names()` with human-readable labels and internal IDs. Save/load uses `currentData()` for theme ID lookup.

## v0.6.2 — Resizable Miller Columns (2026-02-23 00:30)

### Added
- **Resizable Miller Columns** — Replaced fixed-width `QHBoxLayout` with `QSplitter`. Columns still auto-size to fit content, but users can now drag the dividers between columns to manually resize. Splitter handles styled with subtle glass border (teal highlight on hover/press).

### Changed
- `miller_view.py` — `MillerColumn` changed from `Fixed` to `Preferred` size policy with `sizeHint()` override. `MillerView` container replaced with `QSplitter`. Column removal uses `setParent(None)` instead of layout remove.
- `neo-noir-glass.qss` — Added `#millerSplitter` handle styles (2px dark divider, teal hover/press).

## v0.6.1 — Rotate Image (2026-02-23 00:15)

### Added
- **Rotate Left / Rotate Right** — macOS Finder-style image rotation in context menu. Right-click any image file (PNG, JPG, GIF, BMP, WebP, TIFF) to rotate 90 degrees. Uses PIL `transpose()` for lossless rotation. Preserves EXIF data on JPEGs. Auto-refreshes view after rotation.

## v0.6.0 — New Features: Network, Tagging, Favorites DnD, Thumbnail Slider (2026-02-22 23:45)

### Added
- **Network Locations in Sidebar** — Auto-detects GVFS FUSE mounts (`/run/user/UID/gvfs/`), fstab network shares (`/mnt/`), and GIO VolumeMonitor mounts (SMB, NFS, FTP, SFTP). Parses GVFS directory names into human-readable labels (e.g. "mpraid on macpro51.local"). Falls back gracefully if PyGObject unavailable.
- **Drag Folders to Favorites** — Drag any folder from file views onto the sidebar to add it as a custom favorite. Persisted in `~/.config/ultrafinder/settings.json` as `custom_favorites` array.
- **Rename/Remove Custom Favorites** — Right-click context menu on custom favorites with "Rename" (QInputDialog) and "Remove from Favorites" options. Changes persist automatically.
- **Color File Tagging via xattr** (`src/core/file_tags.py`) — Tag files with 7 colors (Red, Orange, Yellow, Green, Blue, Purple, Gray) using Linux extended file attributes (`user.ultrafinder.tag`). Works on ext4, btrfs, xfs, ZFS, tmpfs. Graceful OSError handling for unsupported filesystems.
- **Tags Context Menu** — Right-click any file → Tags submenu with colored dot icons, checkmarks on current tag, and "None" to remove.
- **Tag Dots in File Views** — GhostDelegate and ThumbnailDelegate render 8px colored dots next to tagged files. Cached per-directory to avoid repeated xattr reads.
- **Sidebar Tag Click** — Clicking a tag in the sidebar searches current directory for tagged files and displays count in status bar.
- **Thumbnail Size Slider** — QSlider in preview panel (100-500px range, default 280px) dynamically resizes image thumbnails. Teal accent styling. Persisted in settings as `preview_thumbnail_size`.
- **New App Icon** — Finder-style face icon with Neo-Noir Glass teal/dark theme. Generated at 512, 256, 128, 64, 48, and 22px sizes.

### Fixed
- **Tab Close Button** — Replaced broken QSS-only close button with programmatic QPushButton per-tab via `QTabBar.setTabButton()`. Each tab gets a custom X button that reliably fires click events.

### Changed
- `settings.py` — Added `preview_thumbnail_size` to AppearanceSettings, `custom_favorites` list to SettingsData
- `preview_panel.py` — Max width increased to 500px, slider widget added, image thumbnail uses dynamic size
- `sidebar.py` — Complete rewrite: 4 sections (Favorites, Locations, Network, Tags), DnD support, context menu, GIO integration
- `ghost_delegate.py` — Added tag dot rendering with xattr cache
- `thumbnail_delegate.py` — Added tag dot rendering with xattr cache
- `context_menu.py` — Added Tags submenu with colored dot icons
- `neo-noir-glass.qss` — Added slider styling, custom tab close button styling

## v0.5.0 — Phase 5: Neo-Noir Glass Monitor Restyle (2026-02-23 00:30)

### Added
- **Neo-Noir Glass Monitor Theme** (`resources/themes/neo-noir-glass.qss`) — Complete dark glass design system: teal accent (#14b8a6), gradient backgrounds, glass borders (rgba white shimmer), layered depth shadows, ultra-thin scrollbars (6px, invisible at rest), rounded corners (20px app container, 8-14px cards). 500+ lines of QSS covering every widget.
- **Frameless Floating Window** — Removed OS chrome (FramelessWindowHint), translucent background, 12px body padding creates desktop-visible float gap. QGraphicsDropShadowEffect provides 3D depth. RoundedContainer clips children to 20px rounded corners via QPainterPath mask.
- **Custom Title Bar** (`src/widgets/title_bar.py`) — Canonical layout: [App Icon] [UltraFinder (teal)] [File Explorer for Linux (muted)] ...spacer... [About (flat)] [Settings (flat)] [Minimize (28px circle)] [Maximize (28px circle)] [Close (28px circle, red hover)]. Window dragging via mousePressEvent/mouseMoveEvent. Double-click maximize. Drag-to-unmaximize.
- **About Dialog** (`src/dialogs/about_dialog.py`) — Glass modal: app icon (64px rounded), app name (22px bold), version (14px teal monospace), description, MIT License, GitHub badge (teal gradient pill), email. Frameless with translucent background. Close on X, Escape, or overlay click.
- **Neo Status Bar** — Custom QWidget replacing QStatusBar: left=[green dot] [Status: Ready | N items], right=[v0.4.0 in teal]. Version-only right side per design spec. Status messages auto-reset.
- **App Icon** — Generated teal folder+magnifier icon via PIL. Placed at `src/icon-titlebar.png` and `resources/icons/icon.png`.
- **QSizeGrip** — Bottom-right resize handle for frameless window.

### Changed
- Default theme changed from "light" to "neo-noir-glass" (persisted in settings, CLI overrides).
- Settings dialog theme chooser now includes "neo-noir-glass" as first option.
- QMenuBar hidden in Neo-Noir Glass theme (max-height: 0). All shortcuts wired via QAction on window.
- Command palette inline styles removed — now fully theme-driven via QSS.
- Sidebar styled with teal active state, 3px left border indicator, gradient background.
- Tab bar styled with glass borders, teal selected text, transparent backgrounds.
- All inputs/buttons/dialogs themed with glass borders, teal focus rings, gradient backgrounds.
- Selection color changed from blue (#007AFF) to teal (rgba(20, 184, 166, 0.3)) throughout.

## v0.4.0 — Phase 4: Settings & Preferences (2026-02-22 23:45)

### Added
- **Settings Singleton** (`src/core/settings.py`) — Persistent user preferences with dataclass model, JSON storage at `~/.config/ultrafinder/settings.json`, change signals for theme, opacity, folders_on_top, path_bar, shortcuts, tab display, and context menu visibility. Import/export support. Autostart desktop entry management.
- **Preferences Dialog** (`src/dialogs/settings_dialog.py`) — Full 6-tab QDialog (720×560): Features, Appearance, Keyboard, Tabs, Dual Panel, Other. QListWidget sidebar navigation with QStackedWidget pages. OK/Cancel/Apply/Reset Defaults buttons. Live opacity preview. Settings import/export.
- **ShortcutEdit Widget** (`src/widgets/shortcut_edit.py`) — Custom QKeySequenceEdit wrapper with Clear/Reset buttons and conflict detection across all 22 configurable shortcuts.
- **Edit > Preferences** (Ctrl+,) — Menu item opens settings dialog.
- **Preferences in Command Palette** — "Preferences" command added to Ctrl+Shift+P launcher.
- **Features Settings** — Toggle cut/paste, copy queue, folders-on-top, auto-refresh-on-back, auto-column-width, auto-open-on-hover, path bar context menu, path bar visibility, default hidden files.
- **Appearance Settings** — Theme hot-switch (light/dark), window opacity slider (50-100%), colored sidebar icons, label colors, default view mode, Miller icons, tab index display, tab expansion.
- **Keyboard Settings** — Configurable Enter/Backspace/Delete behavior, Ctrl+1-9 tab switching, 22 customizable keyboard shortcuts with per-action QKeySequenceEdit editors.
- **Tabs Settings** — Tab index numbers, tab expansion, save-on-quit toggle, external navigation behavior, middle-click new tab.
- **Dual Panel Settings** — Toggle/move shortcuts display, second sidebar toggle, middle-click and Ctrl+click sidebar integration.
- **Other Settings** — Start at login (autostart .desktop), preferred terminal (auto/gnome-terminal/konsole/xfce4/alacritty/kitty/xterm), copy path format, confirm delete/trash toggles.
- **Context Menu Visibility** — 20 context menu items individually togglable (Open, Open With, Open in New Tab, Cut, Copy, Paste, Copy Path, Move to, Copy to, New File, New Folder, Rename, Make Symlink, Move to Trash, Delete, New Terminal Here, Launch as Admin, Properties, Refresh).
- **Launch as Administrator** — New context menu item using `pkexec` for elevated file access.
- **Preferred Terminal** — `New Terminal Here` now respects user's terminal preference instead of always auto-detecting.
- **Delete Key Trash** — Delete key now moves selected files to trash (gated by settings).
- **Persisted Theme** — Theme selection saved to settings and auto-loaded on next launch. CLI `--theme` overrides persisted preference.
- **Persisted Window Opacity** — Opacity saved and restored across sessions.
- **Folders On Top Toggle** — Sort proxy now respects `folders_on_top` setting across all views with live toggle.
- **Settings Import/Export** — Export settings to JSON file, import from JSON file for backup and sharing.

### Changed
- `main.py` now initializes Settings singleton before window creation, loads persisted theme (CLI overrides).
- `app.py` connects 6 settings change signals for live updates (theme, opacity, path bar, folders, tabs, general).
- `file_panel.py` keyboard shortcuts gated behind settings (backspace, delete, cut/paste).
- `context_menu.py` all items gated behind per-item visibility settings.
- `folders_first_proxy.py` directories-first sort now toggleable via `set_folders_on_top()`.
- `session.py` save gated behind `save_tabs_on_quit` setting.
- `command_palette.py` added Preferences command.
- Application version bumped to 0.4.0.

## v0.3.0 — Phase 3: Full Feature Integration (2026-02-22 21:30)

### Added
- **Preview Panel (Quick Look)** — Rightmost panel in Miller columns view shows file preview. Image thumbnails (QPixmap scaled), text file previews (first 15 lines, monospace), folder item counts, file metadata (type, size, modified/created dates, permissions). Auto-updates on selection change.
- **Ghost Delegate** — Cut files render at 40% opacity across all views (Miller, List, Icon). Custom QStyledItemDelegate walks proxy chain to resolve paths from QFileSystemModel.
- **Command Palette** — Ctrl+Shift+P opens fuzzy-search command launcher with 20+ commands. Navigate to any location, switch views, toggle features, manage tabs/workspaces, create files/folders, open terminal. Keyboard navigable (Up/Down/Enter/Escape).
- **Session Persistence** — Auto-saves tab state (paths, view modes, active tab, dual pane, hidden files) to `~/.config/ultrafinder/session.json` on quit. Auto-restores on next launch.
- **Workspace Manager** — Save/Load/Delete named workspace snapshots via File menu. Stores full panel state (tabs, paths, view modes, dual pane) as JSON at `~/.config/ultrafinder/workspaces/`.
- **Image Thumbnails** — ThumbnailDelegate renders actual image previews in Icon View for .png, .jpg, .gif, .bmp, .svg, .webp, .tiff, .ico files. Disk cache at `~/.cache/ultrafinder/thumbnails/` keyed by path+mtime+size. In-memory QPixmap cache for instant redraw.
- **Middle-Click New Tab** — Middle-click on any folder in any view opens it in a new tab. Works in Miller, List, and Icon views.
- **Auto-Select on Go Back/Up** — When navigating back or up, the folder you came from is automatically selected and scrolled into view.
- **Drag & Drop** — Drag files between views and between dual panels. QFileSystemModel-native DnD with move as default action. Drop indicator shown.
- **Workspace Commands in Command Palette** — Save Workspace and Load Workspace available from Ctrl+Shift+P.
- **File > Save/Load Workspace** — Menu items for workspace management.
- **View > Command Palette** — Menu item with Ctrl+Shift+P shortcut.

### Changed
- Icon View now uses ThumbnailDelegate (replaces GhostDelegate) — combines thumbnail rendering with cut-file ghosting in a single delegate.
- QFileSystemModel set to `readOnly=False` across all views to enable drag & drop file operations.
- About dialog updated to v0.3.0 with full feature list.
- `closeEvent` now saves session state before shutdown.
- `__init__` now restores previous session on launch.

## v0.2.0 — Phase 2: Feature Parity (2026-02-22 17:50)

### Added
- **Auto-Width Miller Columns** — Columns automatically resize to fit the longest filename (THE #1 XtraFinder feature). No more truncated names. Dynamic sizing from 140px-380px per column.
- **Cut & Paste** — Ctrl+X marks files for cut, Ctrl+V pastes (moves) them. File clipboard singleton with mode tracking.
- **Copy Queue** — Sequential FIFO worker thread for copy/move operations. Queue multiple operations without waiting. Progress reporting and cancellation support.
- **Context Menus** — Full right-click menu on all views: Open, Open in New Tab, Cut/Copy/Paste, Copy Path (POSIX/Terminal/Filename), Move to/Copy to dialogs, New File, New Folder, Rename, Make Symbolic Link, Move to Trash, Delete Permanently, New Terminal Here, Refresh, Properties.
- **Enter/Return Opens** — Enter key opens files/folders (XtraFinder behavior). F2 triggers rename.
- **Backspace Navigation** — Backspace key navigates back in history.
- **Hidden Files Toggle** — Ctrl+H toggles hidden file visibility. Toolbar button and View menu item.
- **Dark Theme** — Complete dark theme with blue accent (#0A84FF). Launch with `--theme dark`.
- **Edit Menu** — Cut, Copy, Paste, Select All with standard shortcuts.
- **Go Menu Expanded** — Back/Forward/Up, Home, Root, Desktop, Documents, Downloads, Pictures, Music, Videos.
- **Reopen Closed Tab** — Ctrl+Shift+T reopens most recently closed tab. Stack holds last 10 closed tabs.
- **Help/About** — About UltraFinder dialog.
- **Trash Support** — Freedesktop-compliant trash with .trashinfo metadata.
- **New Terminal Here** — Auto-detects gnome-terminal, xfce4-terminal, konsole, xterm.
- **File Properties Dialog** — Shows name, path, type, size, permissions, dates, item count for folders.
- **Copy Path Submenu** — POSIX path, terminal-escaped path, filename only, parent directory.
- **CLI Arguments** — `--theme light|dark`, `--path /directory`.

### Changed
- Miller columns now use `QSizePolicy.Fixed` with auto-calculated widths instead of min/max constraints.
- Miller column headers hidden (cleaner look, name-only display per column).
- `QScrollArea.widgetResizable` set to False for proper horizontal scrolling with fixed-width columns.
- Toolbar now includes hidden files toggle button.
- All views now emit `file_open_requested` and `context_menu_requested` signals.
- FoldersFirstProxy now has `set_show_hidden()`/`show_hidden()` methods for dynamic toggle.

## v0.1.0 — Phase 1: Core Shell (2026-02-22 15:55)

### Added
- **Miller Columns View** — Cascading folder navigation with lazy-loading QFileSystemModel, folders-first sorting proxy
- **List View** — Detail view with sortable columns (Name, Size, Type, Date Modified) and alternating row colors
- **Icon View** — Grid icon view with 64px icons and word-wrapped filenames
- **Tab Bar** — Per-panel tabs with close buttons, drag-to-reorder, Ctrl+T/Ctrl+W shortcuts
- **Sidebar** — Favorites (Home, Desktop, Documents, Downloads, Music, Pictures, Videos), Locations (Computer, Filesystem, Trash, removable media), Tags with colored dots
- **Toolbar** — Back/Forward/Up navigation with history tracking, view mode toggle buttons, search button
- **Path Bar** — Clickable breadcrumb navigation at bottom of each panel
- **Status Bar** — Item count, selection count with size display, current path
- **Dual Pane** — Ctrl+Shift+D toggle for side-by-side panels with splitter
- **Navigation History** — Per-tab back/forward/up with proper history stack
- **Light Theme** — XtraFinder-inspired macOS light theme with blue accent color, thin scrollbars, alternating rows
- **Menu Bar** — File (New Tab, Close Tab, New Window, Quit), View (Miller/List/Icon, Dual Pane), Go (Home, Root, Desktop, Documents, Downloads)
- **Launch Script** — `run-source-linux.sh`
