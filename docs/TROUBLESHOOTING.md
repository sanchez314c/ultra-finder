# Troubleshooting

## Glass Effect Not Rendering

**Symptom**: Window appears with solid background instead of translucent glass.

**Fix**: Ensure your compositor supports translucent windows:
- GNOME (Mutter): Works by default
- KDE (KWin): Works by default
- i3/Sway: Add picom compositor
- Check: `xcompmgr` or `picom` is running

## PyQt6 Import Error

**Error**: `ModuleNotFoundError: No module named 'PyQt6'`

**Fix**:
```bash
pip install PyQt6>=6.6
```

If using system Python, you may need `python3 -m pip install PyQt6`.

## Slow Performance on Large Directories

**Symptom**: UI freezes when navigating directories with 10,000+ files.

**Fix**: Quick Filter (Ctrl+F) uses `QSortFilterProxyModel` which can be slow on very large directories. Disable Quick Filter when browsing large directories, or use Miller columns view which only loads one column at a time.

## rsync Not Detected

**Symptom**: File operations work but without progress reporting or delta transfer.

**Fix**: Install rsync:
```bash
sudo apt install rsync
```

UltraFinder checks for rsync on startup. Restart the app after installing.

## Thumbnails Not Loading

**Symptom**: Icon view shows generic file icons instead of image previews.

**Fix**: Thumbnails require Pillow:
```bash
pip install Pillow>=10.0
```

Thumbnails are cached to disk. First load is slow; subsequent loads are instant.

## Embedded Terminal Not Working

**Symptom**: Terminal panel opens but shows blank or errors.

**Fix**: The terminal uses Python's `pty` module with your default shell (`$SHELL`). Verify:
```bash
echo $SHELL
```

If `$SHELL` is not set, the terminal falls back to `/bin/bash`.

## xattr Tags Not Persisting

**Symptom**: Color tags disappear after restart.

**Fix**: Extended attributes require filesystem support. Most Linux filesystems (ext4, btrfs, xfs) support them by default. Check:
```bash
# Verify xattr support
setfattr -n user.test -v "ok" /tmp/test_file
getfattr -n user.test /tmp/test_file
```

Network filesystems (NFS, SMB) may not support extended attributes.

## Build Fails with PyInstaller

**Error**: Missing hidden imports or data files.

**Fix**: Use the provided spec file:
```bash
pyinstaller ultrafinder.spec
```

Do not use `pyinstaller src/main.py` directly; the spec file includes required hidden imports and data files.
