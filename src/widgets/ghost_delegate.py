"""Custom item delegate that renders cut files at 50% opacity (ghosted)
and displays color tag dots from xattr."""

from PyQt6.QtCore import QModelIndex, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFileSystemModel, QPainter
from PyQt6.QtWidgets import QStyledItemDelegate, QStyleOptionViewItem

from core.clipboard import FileClipboard
from core.file_tags import get_tag, get_tag_color


class GhostDelegate(QStyledItemDelegate):
    """Renders files marked for cut at 50% opacity, with color tag dots."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tag_cache: dict[str, str | None] = {}
        self._cache_dir: str = ""

    def invalidate_tag_cache(self):
        """Clear cached tag lookups (call on directory change)."""
        self._tag_cache.clear()
        self._cache_dir = ""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex):
        clipboard = FileClipboard.instance()

        # Resolve the file path from the model
        path = self._resolve_path(index)

        if path and clipboard.is_cut(path):
            painter.save()
            painter.setOpacity(0.4)
            super().paint(painter, option, index)
            painter.restore()
        else:
            super().paint(painter, option, index)

        # Draw tag dot if file is tagged (only on name column / column 0)
        if path and index.column() == 0:
            self._draw_tag_dot(painter, option, path)

    def _draw_tag_dot(self, painter: QPainter, option: QStyleOptionViewItem, path: str):
        """Draw a small colored dot to the right of the item if tagged."""
        # Check cache first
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
        x = option.rect.right() - dot_size - 4
        y = option.rect.center().y() - dot_size // 2
        painter.setBrush(QBrush(QColor(color_hex)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QRectF(x, y, dot_size, dot_size))
        painter.restore()

    def _resolve_path(self, index: QModelIndex) -> str:
        """Walk up through proxy models to reach QFileSystemModel and get the path."""
        model = index.model()

        # Walk through proxy chain
        source_index = index
        while hasattr(model, "sourceModel"):
            source_index = model.mapToSource(source_index)
            model = model.sourceModel()

        if isinstance(model, QFileSystemModel):
            return model.filePath(source_index)
        return ""
