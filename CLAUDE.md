# CLAUDE.md

## Project Overview

**UltraFinder** is a Linux file manager built with Python 3.10+ and PyQt6. Features Miller columns, dual pane, 9 color themes with an 8-layer glass composite visual engine, rsync-powered file operations, folder compare/sync, batch rename, checksum calculator, disk usage analyzer, embedded terminal, and 30+ customizable shortcuts.

**Stack**: Python 3.10+, PyQt6 6.6+, Pillow, rsync, PyInstaller

## Key Architecture

```
src/main.py          # Entry point, CLI args, theme init
src/app.py           # Main window, glass engine, shadow frame, menu bar
src/core/            # Singletons: clipboard, copy queue, settings, themes, session, workspace
src/dialogs/         # Modal tools: batch rename, checksum, disk usage, folder sync, settings
src/widgets/         # UI components: file panel, sidebar, miller view, terminal, command palette
```

## Important Patterns

- **Singletons**: Settings, Clipboard, CopyQueue are module-level singletons accessed via import
- **Themes**: 9 themes defined in `core/themes.py`, each with 5 glass tokens. QSS generated dynamically
- **Glass Engine**: 8-layer composite cached as single QPixmap, repainted only on resize/theme change
- **rsync Integration**: `core/copy_queue.py` spawns rsync subprocesses for all copy/move, falls back to shutil
- **Color Tags**: xattr-based (`user.ultrafinder.tags`), rendered as colored dots via `ghost_delegate.py`
- **Session Persistence**: `core/session.py` auto-saves tabs, paths, view modes on quit

## Commands

```bash
# Run from source
./run-source-linux.sh

# Or directly
python src/main.py

# With theme
python src/main.py --theme dracula

# Build binary
./scripts/build-linux.sh

# Install system-wide
sudo ./scripts/install-linux.sh
```

## Gotchas

- Glass transparency uses `setAttribute(Qt.WA_TranslucentBackground)` which requires a compositor
- `experimentalFeatures` in Qt web engine breaks glass rendering
- The 8-layer glass composite is expensive to build but cached; only rebuilt on resize
- rsync must be installed for smart copy; otherwise falls back to shutil silently
- Embedded terminal uses node-pty equivalent via Python pty module
- Quick Filter (Ctrl+F) uses `QSortFilterProxyModel` which can be slow on directories with 10k+ files
