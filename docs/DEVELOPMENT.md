# Development

## Environment Setup

```bash
git clone https://github.com/sanchez314c/ultrafinder.git
cd ultrafinder
pip install -r requirements.txt
```

## Running

```bash
./run-source-linux.sh
# or
python src/main.py
# with theme
python src/main.py --theme nord
```

## Project Structure

```
src/
├── main.py              # Entry point, CLI, theme init
├── app.py               # MainWindow, glass engine, menus
├── core/                # Singletons and data layer
│   ├── clipboard.py     # Cut/copy/paste queue
│   ├── copy_queue.py    # rsync-powered file operations
│   ├── file_tags.py     # xattr color tagging
│   ├── session.py       # Auto-save/restore
│   ├── settings.py      # JSON settings + signals
│   ├── themes.py        # 9 themes + QSS generator
│   └── workspace.py     # Named workspace snapshots
├── dialogs/             # Modal tool windows
│   ├── batch_rename_dialog.py
│   ├── checksum_dialog.py
│   ├── disk_usage_dialog.py
│   ├── folder_sync_dialog.py
│   └── settings_dialog.py
└── widgets/             # UI components
    ├── file_panel.py    # Main file browser
    ├── sidebar.py       # Navigation sidebar
    ├── miller_view.py   # Miller columns
    ├── terminal_panel.py # Embedded terminal
    └── ... (16 more widget files)
```

## Adding a New Theme

Edit `src/core/themes.py`:

1. Add a new entry to the `THEMES` dict
2. Define all color tokens (bg, fg, accent, border, etc.)
3. Set 5 glass tokens (glass_alpha, noise, vignette, highlight, inner_shadow)
4. The QSS generator handles the rest

## Adding a New Dialog/Tool

1. Create `src/dialogs/my_tool_dialog.py` extending `QDialog`
2. Add menu entry in `app.py` under the Tools menu
3. Connect menu action to dialog launch
4. Use QThread for any filesystem operations

## Code Conventions

- PyQt6 signal/slot for widget communication
- QThread for filesystem I/O (never block the UI thread)
- All file ops through `core/copy_queue.py`
- Settings keys are string constants in `core/settings.py`
- Themes use token dictionaries, not hardcoded colors
