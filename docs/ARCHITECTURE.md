# Architecture

## System Overview

```
main.py (entry point, CLI args, theme init)
    |
    v
app.py (MainWindow)
    ├── Glass Engine (8-layer composite cached as QPixmap)
    ├── Shadow Frame (4-layer manual shadows)
    ├── Menu Bar (File, Edit, View, Tools, Help)
    ├── Toolbar (navigation, view modes, zoom)
    ├── Sidebar (bookmarks, groups, network, tags)
    ├── File Panel(s) (single or dual pane)
    │   ├── Tab Bar (multiple tabs per panel)
    │   ├── Path Bar (breadcrumb navigation)
    │   ├── Quick Filter (Ctrl+F glob filtering)
    │   └── View (Icon / List / Miller columns)
    ├── Terminal Panel (embedded PTY shell)
    ├── Drop Stack (file staging area)
    └── Command Palette (fuzzy search launcher)
```

## Core Modules (`src/core/`)

| Module | Pattern | Purpose |
|--------|---------|---------|
| `settings.py` | Singleton | JSON settings with Qt signals for live updates |
| `themes.py` | Registry | 9 theme definitions, 5 glass tokens each, QSS generator |
| `clipboard.py` | Singleton | Cut/copy/paste FIFO queue with collision resolution |
| `copy_queue.py` | Singleton | rsync-powered sequential copy/move with progress |
| `session.py` | Auto-save | Persists tabs, paths, view modes on quit/launch |
| `workspace.py` | Snapshots | Named layout presets |

## Widget Architecture (`src/widgets/`)

All widgets are PyQt6 QWidget subclasses. Communication between widgets uses Qt signals/slots.

Key data flow:
```
User clicks folder in sidebar
  -> sidebar emits pathChanged signal
  -> file_panel receives, updates QFileSystemModel root
  -> view (icon/list/miller) refreshes
  -> path_bar updates breadcrumbs
  -> terminal panel cd's to new directory
```

## Glass Composite Engine

The 8-layer glass effect is built in `app.py`:

1. Base gradient fill (theme bg color + adjustable alpha)
2. Noise texture (64x64 tile, SoftLight blend)
3. Radial vignette (center-to-edge darkening)
4. Inner contour shadow (4 gradient strips)
5. Top specular highlight (36px band)
6. Bottom reflection (12px mirror at 30%)
7. Double glass border (white shimmer + accent glow)
8. Corner accent glow (radial gradients)

All layers composited into a single QPixmap. Only rebuilt on resize or theme change. The `paintEvent` does a single `drawPixmap()` blit.

## File Operations Flow

```
User triggers copy/move
  -> clipboard.py records operation
  -> User pastes
  -> copy_queue.py checks for rsync
  -> If rsync: spawn subprocess with --progress
  -> If no rsync: use shutil.copy2/move
  -> Progress reported via Qt signals
  -> UI updates progress bar
```
