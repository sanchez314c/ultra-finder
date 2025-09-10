# Deployment

## Distribution Methods

### PyInstaller Binary (Primary)

```bash
./scripts/build-linux.sh
sudo ./scripts/install-linux.sh
```

Installs to `/opt/ultrafinder/` with desktop entry and PATH symlink.

### From Source

```bash
git clone https://github.com/sanchez314c/ultrafinder.git
cd ultrafinder
pip install -r requirements.txt
./run-source-linux.sh
```

### GitHub Releases

Download pre-built tar.gz from GitHub Releases page.

## Platform Support

| Platform | Status |
|----------|--------|
| Linux (X11) | Supported |
| Linux (Wayland via XWayland) | Supported |
| Linux (native Wayland) | Partial (glass effects may not render) |
| macOS | Not supported (PyQt6 glass requires X11 compositor) |
| Windows | Not supported |

## Post-Install Verification

```bash
ultrafinder --theme neo-noir-glass
```

The app should launch with a translucent glass window showing the file manager interface.
