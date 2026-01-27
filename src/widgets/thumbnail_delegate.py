"""Thumbnail delegate — renders image thumbnails in icon/list views with disk caching."""

import hashlib
import os

from PyQt6.QtCore import QModelIndex, QRect, QSize, Qt
from PyQt6.QtGui import QColor, QFileSystemModel, QFontMetrics, QImage, QPainter, QPixmap
from PyQt6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from core.clipboard import FileClipboard
from core.file_tags import get_tag, get_tag_color

# Thumbnail cache directory
THUMB_CACHE_DIR = os.path.expanduser("~/.cache/ultrafinder/thumbnails")
os.makedirs(THUMB_CACHE_DIR, exist_ok=True)

# In-memory cache (path -> QPixmap)
_pixmap_cache: dict[str, QPixmap] = {}
_failed_cache: set[str] = set()

# Image extensions that we generate thumbnails for
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg", ".webp", ".tiff", ".tif", ".ico", ".xpm"}


def _is_image_file(path: str) -> bool:
    ext = os.path.splitext(path)[1].lower()
    return ext in IMAGE_EXTENSIONS


def _thumb_cache_path(path: str, size: int) -> str:
    """Generate a cache file path based on file path + mtime + size."""
    try:
        stat = os.stat(path)
        key = f"{path}:{stat.st_mtime}:{stat.st_size}:{size}"
    except OSError:
        key = f"{path}:{size}"
    digest = hashlib.md5(key.encode()).hexdigest()
    return os.path.join(THUMB_CACHE_DIR, f"{digest}.png")


def _generate_thumbnail(path: str, size: int) -> QPixmap | None:
    """Generate a thumbnail pixmap for an image file. Returns None on failure."""
    try:
        img = QImage(path)
        if img.isNull():
            return None
        scaled = img.scaled(
            QSize(size, size), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        pixmap = QPixmap.fromImage(scaled)
        # Save to disk cache
        cache_path = _thumb_cache_path(path, size)
        pixmap.save(cache_path, "PNG")
        return pixmap
    except Exception:
        return None


def get_thumbnail(path: str, size: int = 64) -> QPixmap | None:
    """Get a thumbnail for the given path, using caches."""
    if path in _failed_cache:
        return None

    # In-memory cache
    cache_key = f"{path}:{size}"
    if cache_key in _pixmap_cache:
        return _pixmap_cache[cache_key]

    # Disk cache
    disk_path = _thumb_cache_path(path, size)
    if os.path.exists(disk_path):
        pixmap = QPixmap(disk_path)
        if not pixmap.isNull():
            _pixmap_cache[cache_key] = pixmap
            return pixmap

    # Generate
    pixmap = _generate_thumbnail(path, size)
    if pixmap:
        _pixmap_cache[cache_key] = pixmap
        return pixmap

    _failed_cache.add(path)
    return None


class ThumbnailDelegate(QStyledItemDelegate):
    """Custom delegate that renders image thumbnails, ghosts cut files, and shows tag dots."""

    def __init__(self, icon_size: int = 64, parent=None):
        super().__init__(parent)
        self._icon_size = icon_size
        self._tag_cache: dict[str, str | None] = {}

    def invalidate_tag_cache(self):
        """Clear cached tag lookups (call on directory change)."""
        self._tag_cache.clear()

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex):
        clipboard = FileClipboard.instance()
        path = self._resolve_path(index)

        # Determine ghost opacity for cut files
        is_cut = path and clipboard.is_cut(path)

        if is_cut:
            painter.save()
            painter.setOpacity(0.4)

        # Check if this is an image file with a thumbnail
        if path and _is_image_file(path) and os.path.isfile(path):
            thumb = get_thumbnail(path, self._icon_size)
            if thumb:
                self._paint_with_thumbnail(painter, option, index, thumb)
                if is_cut:
                    painter.restore()
                # Draw tag dot after thumbnail
                if path:
                    self._draw_tag_dot(painter, option, path)
                return

        # Fallback to default painting
        super().paint(painter, option, index)

        if is_cut:
            painter.restore()

        # Draw tag dot
        if path:
            self._draw_tag_dot(painter, option, path)

    def _paint_with_thumbnail(
        self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex, thumb: QPixmap
    ):
        """Paint item with a custom thumbnail instead of the system icon."""
        # Draw selection/hover background
        style = option.widget.style() if option.widget else None
        if style:
            style.drawPrimitive(QStyle.PrimitiveElement.PE_PanelItemViewItem, option, painter, option.widget)

        rect = option.rect
        name = index.data(Qt.ItemDataRole.DisplayRole) or ""

        # Icon mode layout: icon on top, text below
        if option.decorationPosition == QStyleOptionViewItem.Position.Top:
            # Center thumbnail in the upper portion
            thumb_x = rect.x() + (rect.width() - thumb.width()) // 2
            thumb_y = rect.y() + 4
            painter.drawPixmap(thumb_x, thumb_y, thumb)

            # Draw text below
            text_rect = QRect(
                rect.x() + 2, thumb_y + thumb.height() + 2, rect.width() - 4, rect.height() - thumb.height() - 8
            )
            painter.setPen(
                option.palette.color(
                    option.palette.ColorRole.HighlightedText
                    if option.state & QStyle.StateFlag.State_Selected
                    else option.palette.ColorRole.Text
                )
            )
            fm = QFontMetrics(option.font)
            elided = fm.elidedText(str(name), Qt.TextElideMode.ElideMiddle, text_rect.width())
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, elided)
        else:
            # List mode layout: icon on left, text to right
            icon_rect = QRect(
                rect.x() + 2, rect.y() + (rect.height() - thumb.height()) // 2, thumb.width(), thumb.height()
            )
            painter.drawPixmap(icon_rect.topLeft(), thumb)

            text_rect = QRect(icon_rect.right() + 6, rect.y(), rect.width() - icon_rect.width() - 10, rect.height())
            painter.setPen(
                option.palette.color(
                    option.palette.ColorRole.HighlightedText
                    if option.state & QStyle.StateFlag.State_Selected
                    else option.palette.ColorRole.Text
                )
            )
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, str(name))

    def _draw_tag_dot(self, painter: QPainter, option: QStyleOptionViewItem, path: str):
        """Draw a small colored dot if the file is tagged."""
        from PyQt6.QtCore import QRectF
        from PyQt6.QtGui import QBrush

        if path not in self._tag_cache:
            self._tag_cache[path] = get_tag(path)
        tag = self._tag_cache[path]
        if not tag:
            return
        color_hex = get_tag_color(tag)
        if not color_hex:
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        dot_size = 8
        # Position: top-right corner of item rect
        x = option.rect.right() - dot_size - 4
        y = option.rect.top() + 4
        painter.setBrush(QBrush(QColor(color_hex)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QRectF(x, y, dot_size, dot_size))
        painter.restore()

    def _resolve_path(self, index: QModelIndex) -> str:
        """Walk up through proxy models to reach QFileSystemModel and get the path."""
        model = index.model()
        source_index = index
        while hasattr(model, "sourceModel"):
            source_index = model.mapToSource(source_index)
            model = model.sourceModel()
        if isinstance(model, QFileSystemModel):
            return model.filePath(source_index)
        return ""
