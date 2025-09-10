# Product Requirements Document

## Problem

Linux lacks a modern, visually polished file manager that combines the power of CLI tools (rsync, checksums) with a GUI that looks and feels premium. Existing options are either basic (Nautilus/Thunar) or ugly (Midnight Commander).

## Solution

UltraFinder: a full-featured file manager with Miller columns, dual pane, 9 color themes, 8-layer glass visual engine, and built-in power tools (folder sync, batch rename, checksums, disk analyzer, embedded terminal).

## Target Users

- Linux power users who want a premium file manager
- Developers who need Miller columns and embedded terminal
- Users migrating from macOS who miss Finder/ForkLift/Path Finder

## Core Requirements

### Navigation
- Miller columns, icon view, list view
- Dual pane mode
- Tabbed browsing with reopen closed tabs
- Quick filter with glob support
- Bookmark groups with drag/drop

### File Operations
- rsync-powered copy/move with delta transfer and resume
- Cut/copy/paste with collision resolution
- Drag and drop between panels and external apps
- Drop stack for batch staging
- Color file tagging via xattr

### Power Tools
- Folder compare and sync with direction control
- Batch rename (5 modes: regex, case, numbering, prefix/suffix, extension)
- Checksum calculator with verify mode
- Disk usage analyzer with tree visualization
- Embedded PTY terminal synced to active directory

### Visual
- 8-layer glass composite window
- 9 color themes with live switching
- Adjustable glass transparency
- Frameless floating window with custom title bar
- 30+ customizable keyboard shortcuts

## Non-Goals

- File compression/archive management (use external tools)
- Cloud storage integration (use rclone directly)
- Windows/macOS support (Linux-only, leverages Linux-specific features)

## Success Metrics

- App launches in under 2 seconds
- Navigation between directories is instant (<100ms)
- File operations match rsync CLI performance
- Glass composite renders at 60fps
