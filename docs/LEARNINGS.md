# Learnings

## QGraphicsDropShadowEffect Blurs Text

Using Qt's built-in shadow effect on the main window causes all child widget text to render blurry. The effect applies a full-window blur pass. Solution: paint shadows manually with QPainter using 4 gradient layers. More code, but crisp text.

## Glass Composite Must Be Cached

Building 8 layers per paint event is way too expensive. The composite is built into a QPixmap on resize/theme change, then every `paintEvent` is just a single `drawPixmap()` call. This dropped paint time from ~15ms to <1ms.

## QSortFilterProxyModel Has a Threshold

Quick Filter with `QSortFilterProxyModel` works well up to about 5,000 files. Beyond 10,000, the filter update blocks the UI thread for noticeable time. A background thread approach or incremental filtering would be needed for huge directories.

## rsync Must Be Spawned Per Operation

Can't keep a persistent rsync connection for arbitrary file operations. Each copy/move spawns a new rsync process. The overhead is minimal compared to the transfer time, and it gives clean progress output per operation.

## xattr Tags Survive Renames But Not Cross-Filesystem Moves

Extended attributes are part of the inode. Renaming or moving within the same filesystem preserves them. Moving to a different filesystem (or to a network share) loses them. This is a known limitation.

## Miller Columns Need Dynamic Width

Fixed-width Miller columns look bad. The columns need to auto-size based on content length, but also be manually resizable via splitters. Using `QSplitter` with calculated initial sizes based on the longest filename in each column.

## Wayland Transparency Requires XWayland

Native Wayland doesn't support `WA_TranslucentBackground` the way X11 does. The glass effect only works under XWayland or with compositor-specific extensions. This is a Qt6 limitation, not an UltraFinder bug.
