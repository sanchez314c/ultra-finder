# UltraFinder

![Version](https://img.shields.io/badge/version-1.0.0-teal)
![License](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/python-3.10+-blue)
![PyQt6](https://img.shields.io/badge/PyQt6-6.6+-purple)
![Platform](https://img.shields.io/badge/platform-Linux-orange)

**Ultimate File Manager for Linux** — A high-fidelity Neo-Noir Glass Monitor file manager with Miller columns, dual pane, 9 color themes, rsync-powered file operations, folder comparison, batch rename, embedded terminal, and an 8-layer glass composite visual engine.

![UltraFinder Screenshot](resources/screenshots/ultrafinder-v1.0.0-glass.png)

## Features

### Navigation & Views
- **Miller Columns** — Cascading folder navigation with auto-width, resizable splitters, and preview panel
- **Dual Pane** — Side-by-side file panels with Ctrl+Shift+D toggle
- **Icon View** — Grid layout with disk-cached image thumbnails and adjustable preview size
- **List View** — Detail column view with sortable headers (name, size, date)
- **Tabbed Browsing** — Multiple tabs per panel, reopen closed tabs (Ctrl+Shift+T), drag-to-reorder
- **Quick Filter** — Type-ahead filename filter (Ctrl+F) with glob wildcard support (`*`, `?`, `[`). Filters all views instantly.

### File Operations
- **rsync-Powered Smart Copy** — All copy/move operations automatically use rsync when available. Delta transfer (only changed bytes on re-copy), resume interrupted transfers, progress reporting with per-file granularity. Falls back to shutil if rsync is not installed.
- **Cut/Copy/Paste** — Sequential FIFO queue with collision resolution
- **Drag & Drop** — Full drag and drop support between panels and external apps
- **Drop Stack** — Staging area for collecting files from multiple locations before batch copy/move. Accepts drag-and-drop, shows file count and total size. Toggle with Ctrl+Shift+S.
- **Color File Tagging** — 7-color xattr-based file tagging with visual dots in all views

### Power Tools
- **Recursive Search** — Filename and content search over any root directory (Ctrl+Shift+F). Plain or regex patterns, case toggle, per-line content matches, cancellable background worker.
- **Archive Extract & Compress** — Extract Here / Extract To for zip and the tar family (.tar, .gz, .bz2, .xz, .zst); compress to .zip or .tar.gz from the context menu. Every member is validated against path traversal before anything is extracted.
- **Trash with Undo/Redo** — Deletes go to the XDG Trash with restore support; Ctrl+Z / Ctrl+Shift+Z undo and redo deletes and renames.
- **Git Branch Badge** — The status bar shows the branch of the folder you are in, fetched on a background thread so large repos never stall navigation.
- **Folder Compare & Sync** — Compare two directories with threaded scanning. Color-coded results (identical/modified/left-only/right-only). Sync with direction control (L→R, R→L, bidirectional newer-wins) and orphan deletion. Pre-populates paths from dual pane.
- **Batch Rename** — Multi-file rename with 5 modes: Find & Replace (plain text + regex), Case Conversion (upper/lower/title/sentence), Numbering (prefix + digits + suffix), Prefix/Suffix addition, Extension change. Live preview tree with collision detection.
- **Checksum Calculator** — Compute MD5, SHA-1, SHA-256, or SHA-512 hashes for selected files. Threaded computation with progress bar. Copy all checksums to clipboard. Verify mode: paste an expected hash to highlight matching files.
- **Disk Usage Analyzer** — Directory size analysis with threaded recursive scan. Sorted tree with color-coded percentage bars. Navigate into subdirectories via double-click. Rescan support.
- **Embedded Terminal** — PTY-based shell (Ctrl+\`) that syncs working directory with the active file panel. Full signal support (Ctrl+C/D/Z), arrow keys, tab completion.

### Visual Engine
- **9 Color Themes** — Neo-Noir Glass, Dracula, Nord, Gruvbox, Solarized, Monokai Pro, One Dark, Catppuccin, Tokyo Night
- **8-Layer Glass Composite** — Noise texture, radial vignette, specular highlights, inner contour shadows, double glass border, corner accent glow — all cached as a single QPixmap blit
- **Adjustable Glass Transparency** — Settings slider (0-100%). Desktop bleeds through the glass frame while child widgets stay opaque. 0% = theme default.
- **Multi-Layer Manual Shadows** — 4 shadow layers (ambient, drop, contact, accent glow) painted without QGraphicsDropShadowEffect for crisper text rendering

### Organization
- **Bookmark Groups** — Collapsible bookmark categories in the sidebar. Right-click to create groups, add folders, rename, delete, or move favorites between groups. Persisted across sessions.
- **Command Palette** — Ctrl+Shift+P fuzzy-search launcher with 24+ commands
- **Session Persistence** — Auto-save/restore tabs, paths, view modes on quit/launch
- **Workspaces** — Named workspace snapshots for different project layouts
- **Network Locations** — Auto-detect GVFS, fstab, and GIO network mounts (SMB, NFS, SFTP)
- **Frameless Floating Window** — Custom title bar, edge resize, translucent background
- **30+ Customizable Shortcuts** — Full keyboard settings with conflict detection

## Quick Start

### Prerequisites

- Python 3.10+
- PyQt6 6.6+
- Pillow 10.0+
- Linux with X11 or Wayland (XWayland)
- rsync (optional, recommended for smart copy)

### From Source

```bash
git clone https://github.com/sanchez314c/ultrafinder.git
cd ultrafinder
pip install -r requirements.txt
./run-source-linux.sh
```

### Install Binary

```bash
# Download the latest release
wget https://github.com/sanchez314c/ultrafinder/releases/latest/download/ultrafinder-linux-x64.tar.gz
tar xzf ultrafinder-linux-x64.tar.gz
sudo ./scripts/install-linux.sh
```

### Command Line

```bash
ultrafinder                          # Launch with saved theme
ultrafinder --theme dracula          # Launch with specific theme
ultrafinder --path /home/user/dev    # Open specific directory
```

## Themes

| Theme | Accent | Description |
|-------|--------|-------------|
| Neo-Noir Glass | `#14b8a6` Teal | Default. Void-dark with teal accents |
| Dracula | `#bd93f9` Purple | Classic vampire aesthetic |
| Nord | `#88c0d0` Frost | Arctic color palette |
| Gruvbox Dark | `#fe8019` Orange | Warm, earthy terminal classic |
| Solarized Dark | `#2aa198` Cyan | Precision-engineered palette |
| Monokai Pro | `#a9dc76` Green | Sublime Text's iconic theme |
| One Dark | `#61afef` Blue | Atom editor theme |
| Catppuccin Mocha | `#cba6f7` Mauve | Pastel-toned community favorite |
| Tokyo Night | `#7aa2f7` Blue | Japanese nightscape theme |

All 9 themes carry 5 glass composite tokens (`glass_alpha`, `glass_noise_opacity`, `glass_vignette_opacity`, `glass_highlight_opacity`, `glass_inner_shadow_opacity`) individually tuned for optimal glass depth. Switch themes live via Settings > Appearance or `--theme` CLI flag.

## Project Structure

```
ultrafinder/
├── src/
│   ├── main.py                      # Entry point, CLI args, theme init
│   ├── app.py                       # Main window, glass engine, shadow frame
│   ├── icon-titlebar.png            # Titlebar icon
│   ├── core/
│   │   ├── archive_ops.py           # Archive list/extract/create (traversal-safe)
│   │   ├── clipboard.py             # File cut/copy/paste singleton
│   │   ├── copy_queue.py            # rsync-powered sequential copy/move queue
│   │   ├── desktop.py               # Compositor vs app chrome detection
│   │   ├── dir_size.py              # Background recursive folder sizes
│   │   ├── file_tags.py             # xattr-based color tagging
│   │   ├── git_status.py            # Cached git branch/status queries
│   │   ├── hyprland_window.py       # Hyprland min/max routing (Omarchy)
│   │   ├── portal_dialogs.py        # XDG portal file pickers + fallback
│   │   ├── search_engine.py         # Filename/content search worker
│   │   ├── session.py               # Auto-save/restore session
│   │   ├── settings.py              # JSON settings singleton + signals
│   │   ├── themes.py                # 9-theme token registry + QSS generator
│   │   ├── trash_undo.py            # XDG trash + undo/redo stack
│   │   └── workspace.py             # Named workspace snapshots
│   ├── dialogs/
│   │   ├── about_dialog.py          # Glass modal about
│   │   ├── batch_rename_dialog.py   # Multi-file batch rename (5 modes)
│   │   ├── checksum_dialog.py       # Hash calculator with verify mode
│   │   ├── disk_usage_dialog.py     # Directory size analyzer
│   │   ├── folder_sync_dialog.py    # Folder compare & sync tool
│   │   ├── search_dialog.py         # Recursive file & content search
│   │   └── settings_dialog.py       # 6-tab preferences
│   └── widgets/
│       ├── command_palette.py        # Fuzzy command launcher
│       ├── context_menu.py           # Full right-click menu
│       ├── drop_stack.py             # File staging area
│       ├── file_panel.py             # Tabbed file browser + quick filter
│       ├── folders_first_proxy.py    # Sort proxy with name filter
│       ├── ghost_delegate.py         # Cut-file opacity + tag dots
│       ├── icon_view.py              # Grid icon view
│       ├── list_view.py              # Detail list view
│       ├── miller_view.py            # Cascading column navigation
│       ├── path_bar.py               # Breadcrumb navigation
│       ├── preview_panel.py          # Quick Look file preview
│       ├── shortcut_edit.py          # Key sequence editor
│       ├── sidebar.py                # Favorites/groups/locations/network/tags
│       ├── terminal_panel.py         # Embedded PTY terminal
│       ├── thumbnail_delegate.py     # Disk-cached image thumbnails
│       ├── title_bar.py              # Frameless window title bar
│       └── toolbar.py                # Navigation + view mode toolbar
├── resources/
│   ├── icons/                        # App icons (48-512px)
│   ├── screenshots/                  # App screenshots
│   └── themes/                       # Legacy QSS files
├── scripts/
│   ├── build-linux.sh                # PyInstaller build script
│   └── install-linux.sh              # System installation script
├── pyproject.toml                    # Project metadata + build config
├── requirements.txt                  # Python dependencies
├── ultrafinder.spec                  # PyInstaller build spec
├── run-source-linux.sh               # Dev launcher
├── changelog.md                      # Full version history (CHANGELOG.md)
├── LICENSE                           # MIT
└── README.md
```

## Keyboard Shortcuts

### Navigation

| Action | Default |
|--------|---------|
| Navigate Back | Alt+Left |
| Navigate Forward | Alt+Right |
| Navigate Up | Alt+Up |
| Home | Alt+Home |
| Refresh | F5 |

### Tabs & Windows

| Action | Default |
|--------|---------|
| New Tab | Ctrl+T |
| Close Tab | Ctrl+W |
| Reopen Closed Tab | Ctrl+Shift+T |
| New Window | Ctrl+N |
| Quit | Ctrl+Q |

### Views

| Action | Default |
|--------|---------|
| Icon View | Ctrl+1 |
| List View | Ctrl+2 |
| Miller Columns | Ctrl+3 |
| Show Hidden Files | Ctrl+H |
| Dual Pane | Ctrl+Shift+D |
| Zoom In | Ctrl+= |
| Zoom Out | Ctrl+- |
| Reset Zoom | Ctrl+0 |

### File Operations

| Action | Default |
|--------|---------|
| Cut | Ctrl+X |
| Undo Delete/Rename | Ctrl+Z |
| Redo | Ctrl+Shift+Z |
| Search Files & Content | Ctrl+Shift+F |
| Copy | Ctrl+C |
| Paste | Ctrl+V |
| Rename | F2 |
| Move to Trash | Delete |

### Power Tools

| Action | Default |
|--------|---------|
| Quick Filter | Ctrl+F |
| Stage to Drop Stack | Ctrl+Shift+A |
| Toggle Drop Stack | Ctrl+Shift+S |
| Toggle Terminal | Ctrl+\` |
| Command Palette | Ctrl+Shift+P |
| Preferences | Ctrl+, |

All shortcuts are customizable in Settings > Keyboard with conflict detection.

## Tools Menu

Access all power tools from the **Tools** menu:

- **Command Palette** (Ctrl+Shift+P) — Fuzzy search launcher
- **Folder Compare & Sync** — Compare and synchronize two directories
- **Batch Rename** — Rename multiple files with pattern rules
- **Checksum Calculator** — Compute and verify file hashes
- **Disk Usage Analyzer** — Visualize directory sizes
- **Save/Load Workspace** — Named layout snapshots

## Glass Transparency

UltraFinder renders its window as a floating glass panel with an 8-layer visual composite:

1. **Base fill** — Gradient with adjustable alpha for desktop bleed-through
2. **Noise texture** — 64x64 frosted grain tile, SoftLight blend
3. **Radial vignette** — Center-to-edge ambient occlusion darkening
4. **Inner contour shadow** — 4 gradient strips along all inner edges
5. **Top specular highlight** — 36px band with horizontal sweep
6. **Bottom reflection** — 12px mirror at 30% of top intensity
7. **Double glass border** — Outer white shimmer + inner accent glow
8. **Corner accent glow** — Radial gradients using theme accent color

All layers are composited into a single cached QPixmap. The `paintEvent` is a single `drawPixmap()` blit with zero per-frame overhead.

**Adjusting transparency**: Settings > Appearance > Glass Transparency slider. 0% uses the theme default opacity. Higher values increase desktop bleed-through while child widgets (file lists, menus, dialogs) remain fully opaque.

## rsync Smart Copy

When rsync is installed (recommended), UltraFinder automatically uses it for all copy and move operations:

- **Delta transfer** — Only changed bytes are copied when re-copying a file
- **Resume support** — Interrupted transfers pick up where they left off (`--partial`)
- **Progress reporting** — Per-file transfer progress with percentage
- **Preserves metadata** — Permissions, timestamps, symlinks maintained (`-a` archive mode)
- **Cross-device moves** — Handled via rsync copy + source delete

If rsync is not installed, operations fall back to Python's shutil with standard copy semantics.

## Building

```bash
# Install build dependencies
pip install pyinstaller

# Build single-directory binary
./scripts/build-linux.sh

# Output: dist/ultrafinder/

# System install (copies to /opt/ultrafinder, creates .desktop entry)
sudo ./scripts/install-linux.sh
```

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

See [changelog.md](changelog.md) for full version history.

## License

MIT License — see [LICENSE](LICENSE) for details.

## Acknowledgments

- [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) — Qt bindings for Python
- [Pillow](https://pillow.readthedocs.io/) — Image processing
- [rsync](https://rsync.samba.org/) — Delta file transfer
- Design inspired by macOS Finder, ForkLift, Path Finder, and the Neo-Noir Glass Monitor design system
