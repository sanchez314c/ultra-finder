# FAQ

### Does UltraFinder work on Wayland?

It works on Wayland through XWayland. Native Wayland support is partial; glass transparency effects may not render correctly without a compositor that supports X11-style translucent windows.

### Do I need rsync installed?

No, but it's recommended. Without rsync, file copy/move operations fall back to Python's shutil. You lose delta transfer, resume support, and per-file progress reporting.

### Can I customize keyboard shortcuts?

Yes. Go to Settings (Ctrl+,) > Keyboard tab. All 30+ shortcuts are customizable with conflict detection.

### How do I switch themes?

Settings > Appearance, or launch with `--theme <name>`. Available themes: neo-noir-glass, dracula, nord, gruvbox, solarized, monokai-pro, one-dark, catppuccin, tokyo-night.

### What is the Drop Stack?

A staging area (Ctrl+Shift+S) where you can collect files from multiple directories before batch-copying or moving them all at once. Drag files into it or select files and press Ctrl+Shift+A.

### How does Folder Compare work?

Tools > Folder Compare & Sync. Select two directories and it scans them in a background thread, showing color-coded results (identical, modified, left-only, right-only). You can then sync with direction control.

### Can I use it as a default file manager?

Yes. After system installation (`install-linux.sh`), set UltraFinder as the default file manager in your desktop settings. The .desktop file includes the appropriate MIME types.

### Why is the glass effect not showing?

Your desktop compositor must support translucent windows. On GNOME (Mutter) and KDE (KWin), this works by default. If using a tiling WM without a compositor, add one (picom, compton).
