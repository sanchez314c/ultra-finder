"""Preview panel — Quick Look-style file preview for Miller columns.

Upgrades:
    - Folders show the real recursive size via core.dir_size's DirSizeManager,
      updating live when size_ready fires for the previewed path.
    - Archives (.zip, .tar.gz, .tgz, .tar.bz2, .tar.xz, .tar.zst, .7z) get an
      inline contents preview (entry count + first entries) via
      core.archive_ops.list_archive.
    - Images get Pillow dimensions + basic EXIF (camera / date) metadata rows.
"""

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

#: Archive suffixes that get an inline contents preview (longest first).
ARCHIVE_SUFFIXES = (
    ".tar.bz2", ".tar.gz", ".tar.xz", ".tar.zst", ".7z",
    ".tbz2", ".tgz", ".txz", ".tzst", ".zip", ".tar",
)

#: How many archive entries to list inline before truncating.
ARCHIVE_PREVIEW_LIMIT = 50

#: Archives above this size, or in slow formats (.7z shells a CLI,
#: .tar.zst/.tzst decompress to a temp file), fall back to the file icon
#: instead of an inline listing so previewing never freezes the UI thread.
ARCHIVE_INLINE_MAX_BYTES = 64 * 1024 * 1024
_ARCHIVE_SLOW_SUFFIXES = (".7z", ".tar.zst", ".tzst")

# Pillow baseline-IFD EXIF tags used for the metadata section.
_EXIF_TAG_MAKE = 271
_EXIF_TAG_MODEL = 272
_EXIF_TAG_DATETIME = 306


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
        self._size_row = None  # QLabel showing the previewed folder's size
        self._size_path = None  # Path the size row belongs to (stale-signal guard)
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
        self._disconnect_dir_size()
        self._clear_info()

        if not os.path.exists(path):
            self.clear()
            return

        self.setVisible(True)  # Show panel when previewing content
        self._current_image_path = None  # Only image previews re-render on slider change

        name = os.path.basename(path)
        self.name_label.setText(name)

        if os.path.isdir(path):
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
            self._start_folder_size(path)
        else:
            # Thumbnail / inline preview
            mime, _ = mimetypes.guess_type(path)
            archive_suffix = self._match_archive_suffix(path)
            if archive_suffix:
                self._show_archive_preview(path)
                self._add_info("Type", f"Archive ({archive_suffix})")
            elif mime and mime.startswith("image/"):
                self._show_image_thumbnail(path)
                self._add_info("Type", mime)
                self._add_image_metadata(path)
            elif mime and mime.startswith("text/"):
                self._show_text_preview(path)
                self._add_info("Type", mime)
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

    # ── folder size (live, via DirSizeManager) ────────────────────────────

    def _start_folder_size(self, path: str):
        """Show the real recursive folder size, updating live via DirSizeManager."""
        try:
            from core.dir_size import format_size, get_dir_size_manager

            manager = get_dir_size_manager()
            size = manager.request_size(path)
            if size is None:
                # Walk scheduled: placeholder now, real value when size_ready fires.
                self._size_row = self._add_info("Size", "...")
                self._size_path = path
                manager.size_ready.connect(self._on_dir_size_ready)
            else:
                self._add_info("Size", format_size(size))
        except Exception:
            pass

    def _on_dir_size_ready(self, path: str, total_bytes: int):
        """DirSizeManager.size_ready slot — refresh the size row for our folder."""
        if path != self._size_path:
            return  # stale result for a folder no longer previewed
        row = self._size_row
        self._disconnect_dir_size()
        try:
            from core.dir_size import format_size

            text = format_size(total_bytes)
        except Exception:
            text = f"{int(total_bytes)} B"
        if row is not None:
            row.setText(f"<b>Size:</b> {text}")

    def _disconnect_dir_size(self):
        """Stop tracking folder-size updates (new preview or clear)."""
        self._size_row = None
        self._size_path = None
        try:
            from core.dir_size import get_dir_size_manager

            get_dir_size_manager().size_ready.disconnect(self._on_dir_size_ready)
        except (TypeError, RuntimeError):
            pass  # not currently connected / manager gone

    # ── archive contents preview ──────────────────────────────────────────

    @staticmethod
    def _match_archive_suffix(path: str) -> str | None:
        """Return the archive suffix this path ends with, or None."""
        lower = path.lower()
        for suffix in ARCHIVE_SUFFIXES:
            if lower.endswith(suffix):
                return suffix
        return None

    def _show_archive_preview(self, path: str):
        """Inline preview of archive contents: entry count + first entries."""
        try:
            too_big = os.path.getsize(path) > ARCHIVE_INLINE_MAX_BYTES
        except OSError:
            too_big = True
        if too_big or path.lower().endswith(_ARCHIVE_SLOW_SUFFIXES):
            # Slow format (7z CLI / zstd decompress) or huge archive: icon
            # fallback, same as corrupt archives, so the UI never freezes.
            self._show_file_icon(path)
            return
        try:
            from core.archive_ops import list_archive

            entries = list_archive(path)
        except Exception:
            self._show_file_icon(path)  # corrupt / unsupported backend: icon fallback
            return

        lines = []
        for entry in entries[:ARCHIVE_PREVIEW_LIMIT]:
            display = entry["name"] + ("/" if entry["is_dir"] else "")
            if not entry["is_dir"]:
                display += f"  ({entry['size']} B)"
            lines.append(display)
        if len(entries) > ARCHIVE_PREVIEW_LIMIT:
            lines.append(f"… and {len(entries) - ARCHIVE_PREVIEW_LIMIT} more")

        self.thumbnail_label.setText("\n".join(lines) if lines else "(empty archive)")
        self.thumbnail_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.thumbnail_label.setFont(QFont("Monospace", 8))
        self.thumbnail_label.setWordWrap(True)
        self._add_info("Entries", str(len(entries)))

    # ── image metadata (Pillow) ───────────────────────────────────────────

    def _add_image_metadata(self, path: str):
        """Add Pillow dimensions + basic EXIF (camera / date) rows when present."""
        try:
            from PIL import Image

            with Image.open(path) as img:
                self._add_info("Dimensions", f"{img.width} x {img.height}")
                exif = img.getexif()
                camera = " ".join(
                    part
                    for part in (
                        self._exif_text(exif.get(_EXIF_TAG_MAKE)),
                        self._exif_text(exif.get(_EXIF_TAG_MODEL)),
                    )
                    if part
                )
                if camera:
                    self._add_info("Camera", camera)
                date = self._exif_text(exif.get(_EXIF_TAG_DATETIME))
                if date:
                    self._add_info("Date", date)
        except Exception:
            pass

    @staticmethod
    def _exif_text(value) -> str:
        """EXIF values may arrive as str or bytes; normalize to clean text."""
        if isinstance(value, bytes):
            return value.decode("utf-8", "replace").replace("\x00", " ").strip()
        if value is None:
            return ""
        return str(value).replace("\x00", " ").strip()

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

    def _add_info(self, label: str, value: str) -> QLabel:
        row = QLabel(f"<b>{label}:</b> {value}")
        row.setObjectName("previewInfoRow")
        row.setWordWrap(True)
        self.info_layout.addWidget(row)
        return row

    def _clear_info(self):
        while self.info_layout.count():
            child = self.info_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

    def clear(self):
        self._disconnect_dir_size()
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
