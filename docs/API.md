# API Reference

## CLI Arguments

| Argument | Description |
|----------|-------------|
| `--theme <name>` | Launch with specific theme (neo-noir-glass, dracula, nord, etc.) |
| `--path <dir>` | Open specific directory on launch |

## Core Singletons

### Settings (`core/settings.py`)

```python
from core.settings import settings
value = settings.get("key", default)
settings.set("key", value)  # Emits settingsChanged signal
```

Key settings keys: `theme`, `show_hidden`, `view_mode`, `glass_transparency`, `font_size`, `shortcuts`

### Clipboard (`core/clipboard.py`)

```python
from core.clipboard import clipboard
clipboard.cut(file_paths)
clipboard.copy(file_paths)
clipboard.paste(destination)  # Returns operation result
```

### CopyQueue (`core/copy_queue.py`)

```python
from core.copy_queue import copy_queue
copy_queue.enqueue(source, dest, mode="copy")  # or "move"
# Emits: progress(percent, filename), completed(), error(msg)
```

## Theme Tokens

Each theme provides these glass tokens:

| Token | Type | Description |
|-------|------|-------------|
| `glass_alpha` | float (0-1) | Base window transparency |
| `glass_noise_opacity` | float | Noise texture intensity |
| `glass_vignette_opacity` | float | Edge darkening intensity |
| `glass_highlight_opacity` | float | Top specular highlight |
| `glass_inner_shadow_opacity` | float | Inner contour shadow |

## Qt Signals

### MainWindow
- `themeChanged(str)` - Theme name changed
- `viewModeChanged(str)` - "icon", "list", or "miller"

### FilePanel
- `pathChanged(str)` - Current directory changed
- `selectionChanged(list)` - Selected files changed

### CopyQueue
- `progress(int, str)` - Percent complete + current filename
- `completed()` - All operations done
- `error(str)` - Error message

## Extended Attributes (xattr)

| Attribute | Purpose |
|-----------|---------|
| `user.ultrafinder.tags` | Comma-separated color tag names |

## Command Palette Commands

24+ commands available via Ctrl+Shift+P. Commands are registered in `widgets/command_palette.py`.
