# Build & Compile

## PyInstaller Build

```bash
# Install build dependency
pip install pyinstaller

# Build single-directory binary
./scripts/build-linux.sh

# Output: dist/ultrafinder/
```

The build uses `ultrafinder.spec` for PyInstaller configuration. This spec file defines:
- Entry point: `src/main.py`
- Hidden imports for PyQt6 modules
- Data files: icons, themes, resources
- Binary output directory

## System Installation

After building:

```bash
sudo ./scripts/install-linux.sh
```

This copies the built binary to `/opt/ultrafinder/` and creates:
- Desktop entry at `/usr/share/applications/ultrafinder.desktop`
- Icon at `/usr/share/icons/ultrafinder.png`
- Symlink at `/usr/local/bin/ultrafinder`

## Dependencies for Build

```
Python 3.10+
PyQt6 >= 6.6
Pillow >= 10.0
pyinstaller
```

## Build Flags

Use all CPU cores for faster compilation:

```bash
export PYINSTALLER_JOBS=$(nproc)
pyinstaller ultrafinder.spec
```
