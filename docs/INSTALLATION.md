# Installation

## Prerequisites

- Python 3.10+
- PyQt6 6.6+
- Pillow 10.0+
- Linux with X11 or Wayland (XWayland)
- rsync (optional, recommended for smart copy)

## From Source

```bash
git clone https://github.com/sanchez314c/ultrafinder.git
cd ultrafinder
pip install -r requirements.txt
./run-source-linux.sh
```

## Install Binary

```bash
wget https://github.com/sanchez314c/ultrafinder/releases/latest/download/ultrafinder-linux-x64.tar.gz
tar xzf ultrafinder-linux-x64.tar.gz
sudo ./scripts/install-linux.sh
```

This installs to `/opt/ultrafinder/` and creates a `.desktop` entry.

## Install rsync (recommended)

```bash
sudo apt install rsync  # Ubuntu/Debian
sudo dnf install rsync  # Fedora
sudo pacman -S rsync    # Arch
```

Without rsync, file operations fall back to Python's shutil.

## Verification

```bash
ultrafinder              # If installed system-wide
./run-source-linux.sh    # If running from source
python src/main.py       # Direct Python launch
```

## CLI Options

```bash
ultrafinder --theme dracula       # Launch with specific theme
ultrafinder --path /home/user     # Open specific directory
```
