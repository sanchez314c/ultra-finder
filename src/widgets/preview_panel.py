"""Preview panel — Quick Look-style file preview for Miller columns."""

import mimetypes
import os

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFont, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStyle,
    QStyleOption,
    QVBoxLayout,
    QWidget,
)


class PreviewPanel(QWidget):
    """Rightmost panel in Miller view showing file preview and metadata."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("previewPanel")
        self.setAutoFillBackground(True)
        self.setMinimumWidth(200)
        self.setMaximumWidth(500)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self._current_image_path = None  # Track for re-render on slider change
        self._thumb_max_size = 280  # Default, overridden by settings
        self._setup_ui()
        self._load_thumb_size()
        self.clear()
        self.setVisible(False)  # Hidden until something is previewed

    def paintEvent(self, event):
        """Paint QSS background — required for plain QWidget with WA_TranslucentBackground."""
        opt = QStyleOption()
        opt.initFrom(self)
        p = QPainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # Thumbnail/icon area
        self.thumbnail_label = QLabel()
        self.thumbnail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumbnail_label.setMinimumHeight(160)
        self.thumbnail_label.setObjectName("previewThumbnail")
        layout.addWidget(self.thumbnail_label)

        # Filename
        self.name_label = QLabel()
        self.name_label.setObjectName("previewName")
        self.name_label.setWordWrap(True)
        self.name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = self.name_label.font()
        font.setPointSize(12)
        font.setBold(True)
        self.name_label.setFont(font)
        layout.addWidget(self.name_label)

        # Metadata scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.info_widget = QWidget()
        self.info_layout = QVBoxLayout(self.info_widget)
        self.info_layout.setContentsMargins(0, 0, 0, 0)
        self.info_layout.setSpacing(4)
        scroll.setWidget(self.info_widget)

        layout.addWidget(scroll, stretch=1)

        # Thumbnail size slider
        slider_row = QWidget()
        slider_row.setObjectName("previewSliderRow")
        slider_layout = QHBoxLayout(slider_row)
        slider_layout.setContentsMargins(0, 4, 0, 0)
        slider_layout.setSpacing(6)

        slider_label = QLabel("Size:")
        slider_label.setObjectName("previewSliderLabel")
        slider_layout.addWidget(slider_label)

        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setObjectName("previewSizeSlider")
        self.size_slider.setRange(100, 500)
        self.size_slider.setValue(self._thumb_max_size)
        self.size_slider.setTickInterval(50)
        self.size_slider.valueChanged.connect(self._on_slider_changed)
        slider_layout.addWidget(self.size_slider, stretch=1)

        self.size_value_label = QLabel(f"{self._thumb_max_size}px")
        self.size_value_label.setObjectName("previewSliderValue")
        self.size_value_label.setFixedWidth(40)
        slider_layout.addWidget(self.size_value_label)

        layout.addWidget(slider_row)

    def _load_thumb_size(self):
        """Load thumbnail size from settings."""
        try:
            from core.settings import Settings

            self._thumb_max_size = Settings.instance().appearance.preview_thumbnail_size
            self.size_slider.setValue(self._thumb_max_size)
            self.size_value_label.setText(f"{self._thumb_max_size}px")
        except Exception:
            pass

    def _on_slider_changed(self, value: int):
        """Handle slider value change — re-render thumbnail at new size."""
        self._thumb_max_size = value
        self.size_value_label.setText(f"{value}px")
        # Persist to settings
        try:
            from core.settings import Settings

            settings = Settings.instance()
            settings.appearance.preview_thumbnail_size = value
            settings.save()
        except Exception:
            pass
        # Re-render current image if one is being previewed
        if self._current_image_path:
            self._show_image_thumbnail(self._current_image_path)

    def preview_path(self, path: str):
        """Update the preview to show info about the given path."""
        self._clear_info()

        if not os.path.exists(path):
            self.clear()
            return

        self.setVisible(True)  # Show panel when previewing content

        name = os.path.basename(path)
        self.name_label.setText(name)

        is_dir = os.path.isdir(path)

        # Thumbnail
        if is_dir:
            self._show_folder_icon()
            self._add_info("Type", "Folder")
            try:
                items = os.listdir(path)
                visible = [i for i in items if not i.startswith(".")]
                self._add_info("Contents", f"{len(visible)} items")
                if len(items) != len(visible):
                    self._add_info("Hidden", f"{len(items) - len(visible)} hidden items")
            except PermissionError:
                self._add_info("Contents", "Permission denied")
        else:
            # Try to show image thumbnail
            mime, _ = mimetypes.guess_type(path)
            if mime and mime.startswith("image/"):
                self._show_image_thumbnail(path)
            elif mime and mime.startswith("text/"):
                self._show_text_preview(path)
            else:
                self._show_file_icon(path)

            self._add_info("Type", mime or "Unknown")
            try:
                size = os.path.getsize(path)
                self._add_info("Size", self._format_size(size))
            except OSError:
                pass

        # Common metadata
        try:
            stat = os.stat(path)
            from datetime import datetime

            mod_time = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
            self._add_info("Modified", mod_time)
            create_time = datetime.fromtimestamp(stat.st_ctime).strftime("%Y-%m-%d %H:%M")
            self._add_info("Created", create_time)
            self._add_info("Permissions", oct(stat.st_mode)[-3:])
        except OSError:
            pass

        self.info_layout.addStretch()

    def _show_image_thumbnail(self, path: str):
        self._current_image_path = path
        try:
            pixmap = QPixmap(path)
            if not pixmap.isNull():
                s = self._thumb_max_size
                aspect_h = int(s * 0.714)  # ~5:7 aspect ratio
                scaled = pixmap.scaled(
                    QSize(s, aspect_h), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
                self.thumbnail_label.setPixmap(scaled)
                self.thumbnail_label.setMinimumHeight(min(aspect_h, 160))
                return
        except Exception:
            pass
        self._current_image_path = None
        self._show_file_icon(path)

    def _show_text_preview(self, path: str):
        """Show first few lines of a text file."""
        try:
            with open(path, "r", errors="replace") as f:
                text = f.read(2000)
            lines = text.split("\n")[:15]
            preview = "\n".join(lines)
            if len(text) >= 2000:
                preview += "\n..."

            self.thumbnail_label.setText(preview)
            self.thumbnail_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            font = QFont("Monospace", 8)
            self.thumbnail_label.setFont(font)
            self.thumbnail_label.setWordWrap(True)
            self.thumbnail_label.setObjectName("previewTextContent")
        except Exception:
            self._show_file_icon(path)

    def _show_folder_icon(self):
        from PyQt6.QtGui import QIcon

        icon = QIcon.fromTheme("folder")
        if not icon.isNull():
            pixmap = icon.pixmap(QSize(96, 96))
            self.thumbnail_label.setPixmap(pixmap)
        else:
            self.thumbnail_label.setText("📁")
            self.thumbnail_label.setFont(QFont("", 48))

    def _show_file_icon(self, path: str):
        from PyQt6.QtCore import QFileInfo
        from PyQt6.QtWidgets import QFileIconProvider

        provider = QFileIconProvider()
        icon = provider.icon(QFileInfo(path))
        if not icon.isNull():
            pixmap = icon.pixmap(QSize(96, 96))
            self.thumbnail_label.setPixmap(pixmap)
        else:
            self.thumbnail_label.setText("📄")
            self.thumbnail_label.setFont(QFont("", 48))

    def _add_info(self, label: str, value: str):
        row = QLabel(f"<b>{label}:</b> {value}")
        row.setObjectName("previewInfoRow")
        row.setWordWrap(True)
        row.setObjectName("previewInfoRow")
        self.info_layout.addWidget(row)

    def _clear_info(self):
        while self.info_layout.count():
            child = self.info_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

    def clear(self):
        self._clear_info()
        self.thumbnail_label.clear()
        self.thumbnail_label.setStyleSheet("")
        self.thumbnail_label.setFont(QFont())
        self.name_label.setText("")
        self._current_image_path = None
        self.setVisible(False)  # Hide when nothing to preview

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        from utils import format_size

        return format_size(size_bytes)
