# Contributing to UltraFinder

Thanks for your interest in contributing to UltraFinder. This guide covers setup, conventions, and the PR process.

## Dev Environment Setup

**Requirements:**
- Python 3.10+
- PyQt6 6.6+
- Pillow 10.0+
- Linux with X11 or Wayland (XWayland)
- rsync (optional, recommended)

**Setup:**
```bash
git clone https://github.com/sanchez314c/ultrafinder.git
cd ultrafinder
pip install -r requirements.txt
./run-source-linux.sh
```

**Optional dev tools:**
```bash
pip install pyinstaller ruff black
```

## Running from Source

```bash
./run-source-linux.sh                        # Launch with default theme
./run-source-linux.sh --theme dracula        # Launch with specific theme
./run-source-linux.sh --path /home/user/dev  # Open specific directory
```

## Project Structure

```
src/
├── main.py          # Entry point — CLI args, theme init, window creation
├── app.py           # Main window, glass engine, menu bar, shadow frame
├── core/            # Business logic — settings, clipboard, copy queue, themes
├── dialogs/         # Modal dialogs — settings, batch rename, checksum, etc.
└── widgets/         # UI widgets — file panels, views, sidebar, terminal, etc.
```

Key singletons (access via `.instance()`):
- `Settings` — persistent user preferences, emits change signals
- `FileClipboard` — cut/copy/paste state with ghost visual tracking
- `WorkspaceManager` — named workspace save/restore
- `CopyQueue` — sequential rsync-powered file operations

## Code Conventions

- **Line length**: 120 characters (configured in `pyproject.toml`)
- **Python version**: 3.10+ syntax (use `X | Y` unions, `match/case` where appropriate)
- **Formatting**: Black-compatible (run `black src/` before committing)
- **Linting**: Ruff (`ruff check src/`)
- **Naming**: `snake_case` for functions/variables, `PascalCase` for classes, `_private` prefix for private members
- **Signals**: PyQt6 signals use `pyqtSignal`, connected with `.connect()`
- **Object names**: Set `setObjectName()` on every widget for QSS targeting
- **Mutability**: Return new objects, don't mutate in-place where possible
- **Error handling**: Catch `OSError` explicitly for filesystem operations; never silently swallow errors

## Making Changes

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/your-feature-name`
3. Write your code following the conventions above
4. Test manually with `./run-source-linux.sh`
5. Update `CHANGELOG.md` with what you changed and why
6. Open a Pull Request against `main`

## Adding a New Theme

Themes live in `src/core/themes.py` in the `THEME_REGISTRY` dict. Each theme needs:
- Standard color tokens (`bg_void`, `bg_surface`, `bg_card`, `bg_tertiary`, `bg_sidebar`, `bg_alt_row`)
- Text tokens (`text_primary`, `text_secondary`, `text_muted`, `text_dim`, `text_bright`)
- Accent tokens (`accent`, `accent_hover`, `accent_rgb`)
- Border tokens (`border_subtle`, `border_glass`, `border_hover`)
- Status/danger (`status_dot`, `danger`)
- Scrollbar tokens (`scrollbar_rest`, `scrollbar_hover`)
- Container tokens (`container_top`, `container_bottom`)
- Glass composite tokens (`glass_alpha`, `glass_noise_opacity`, `glass_vignette_opacity`, `glass_highlight_opacity`, `glass_inner_shadow_opacity`)

## Adding a New Dialog

1. Create `src/dialogs/your_dialog.py` — subclass `QDialog`
2. Apply theme-aware styling via `setObjectName()` and QSS
3. Add it to `src/dialogs/__init__.py`
4. Wire it into the Tools menu in `src/app.py`

## Adding a New Setting

1. Add the field to the appropriate dataclass in `src/core/settings.py` (`FeaturesSettings`, `AppearanceSettings`, etc.)
2. Add a corresponding signal to the `Settings` class if live updates are needed
3. Add the UI control in `src/dialogs/settings_dialog.py`
4. Connect the signal in `src/app.py` `__init__`

## Code of Conduct

See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
