# TODO

## Known Issues

- [ ] Glass transparency doesn't work on native Wayland (requires XWayland)
- [ ] Quick Filter slow on directories with 10,000+ files
- [ ] xattr tags lost on cross-filesystem moves
- [ ] No automated test suite

## Planned Features

### v0.9
- [ ] File preview for PDF, video, and audio
- [ ] Bookmark import from Nautilus/Thunar
- [ ] Search functionality (recursive filename + content search)
- [ ] Recent files panel

### v1.0
- [ ] Plugin system for custom tools
- [ ] Archive management (zip, tar, 7z)
- [ ] Trash management with restore
- [ ] Multi-monitor window positioning

### v1.1
- [ ] Git integration (show modified/untracked status)
- [ ] Image gallery mode with slideshow
- [ ] Custom file type associations
- [ ] Bulk metadata editor (EXIF, tags)

## Technical Debt

- [ ] Add pytest test suite for core modules
- [ ] Add type hints throughout codebase
- [ ] Refactor glass engine into separate module
- [ ] Performance optimization for large directories (virtual scrolling)
- [ ] CI/CD pipeline with PyInstaller builds
- [ ] Flatpak/Snap packaging
