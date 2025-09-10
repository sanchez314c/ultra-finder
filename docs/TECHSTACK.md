# Technology Stack

## Runtime

| Technology | Version | Purpose |
|-----------|---------|---------|
| Python | 3.10+ | Core language |
| PyQt6 | 6.6+ | GUI framework, widgets, signals/slots |
| Pillow | 10.0+ | Image processing for thumbnails and previews |
| rsync | (system) | Delta file transfer, smart copy/move |

## Build

| Technology | Version | Purpose |
|-----------|---------|---------|
| PyInstaller | latest | Freeze Python app into standalone binary |
| pyproject.toml | - | Project metadata and build configuration |

## System Integration

| Technology | Purpose |
|-----------|---------|
| xattr (extended attributes) | Color file tagging persistence |
| pty (Python stdlib) | Embedded terminal shell spawning |
| QFileSystemModel (Qt) | Real-time filesystem monitoring and display |
| GVFS/GIO | Network mount detection (SMB, NFS, SFTP) |
| inotify (via Qt) | File change notifications |

## Design System

| Component | Implementation |
|-----------|---------------|
| 9 color themes | Token dictionaries in `core/themes.py` |
| 8-layer glass composite | Cached QPixmap with SoftLight blending |
| 4-layer manual shadows | Direct QPainter rendering (no QGraphicsEffect) |
| QSS (Qt Style Sheets) | Dynamically generated from theme tokens |

## Architecture Decisions

- **PyQt6 over tkinter**: Full-featured widget set, native look, signal/slot architecture, QFileSystemModel
- **rsync over shutil**: Delta transfer, resume support, per-file progress reporting
- **xattr over database**: Tags stored on the file itself, survive renames and moves
- **QPixmap caching**: Glass composite built once on resize, single blit per paint event
- **Manual shadows over QGraphicsDropShadowEffect**: Crisper text rendering, no blur artifacts
