"""UltraFinder main application window — Neo-Noir Glass Monitor edition."""

import os
import random

from PyQt6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QImage,
    QKeySequence,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QRegion,
)
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenuBar,
    QSplitter,
    QStyle,
    QStyleOption,
    QVBoxLayout,
    QWidget,
)

from core.clipboard import FileClipboard
from core.copy_queue import CopyQueue
from core.desktop import (
    APP_MARGIN,
    DEFAULT_HEIGHT,
    DEFAULT_WIDTH,
    PANEL_RADIUS,
    RESIZE_GRAB_WIDTH,
    chrome_mode,
)
from core.dir_size import get_dir_size_manager
from core.git_status import get_git_status_async
from core.session import restore_session, save_session
from core.settings import Settings
from core.trash_undo import UndoStack
from core.workspace import WorkspaceManager
from widgets.command_palette import CommandPalette, build_commands
from widgets.drop_stack import DropStack
from widgets.file_panel import FilePanel
from widgets.sidebar import Sidebar
from widgets.terminal_panel import TerminalPanel
from widgets.title_bar import TitleBar


class _GitBadgeRelay(QObject):
    """Marshals git-status results from the worker thread onto the GUI thread."""

    status_ready = pyqtSignal(object)


def _build_noise_tile(size: int = 64) -> QImage:
    """Generate a small grayscale noise tile for frosted glass texture."""
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 0))
    for y in range(size):
        for x in range(size):
            v = random.randint(0, 255)
            img.setPixelColor(x, y, QColor(v, v, v, 255))
    return img


# Module-level cached noise tile (generated once)
_NOISE_TILE = _build_noise_tile(64)


class GlassShadowFrame(QWidget):
    """Outer frame that paints 4 manual shadow layers around the glass container.

    Replaces QGraphicsDropShadowEffect — no offscreen buffer means crisper text.
    Shadows painted as concentric rounded rects with decreasing alpha.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("glassShadowFrame")
        self.setAutoFillBackground(False)
        self._shadow_cache: QPixmap | None = None
        self._accent_color = QColor(20, 184, 166)  # default teal
        self._container_radius = 18
        self._shadow_enabled = True

    def set_shadow_enabled(self, enabled: bool):
        """Disable shadow painting in compositor-chrome mode (compositor draws it)."""
        self._shadow_enabled = enabled
        self._shadow_cache = None
        self.update()

    def set_accent_color(self, color: QColor):
        self._accent_color = color
        self._shadow_cache = None
        self.update()

    def _rebuild_shadow_cache(self):
        """Build a QPixmap with 4 shadow layers painted as concentric rounded rects."""
        w, h = self.width(), self.height()
        if w < 1 or h < 1:
            return
        pix = QPixmap(w, h)
        pix.fill(QColor(0, 0, 0, 0))
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        margin = 18  # matches outer_layout margins
        cr = self._container_radius
        # Container rect (where the glass panel sits)
        cx, cy = margin, margin
        cw, ch = w - margin * 2, h - margin * 2

        # ── Layer 1: Ambient shadow (even surround, whisper-light) ──
        for i in range(8):
            alpha = max(0, 18 - i * 2)
            spread = i * 1.5
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(
                QRectF(cx - spread, cy - spread, cw + spread * 2, ch + spread * 2), cr + spread * 0.5, cr + spread * 0.5
            )

        # ── Layer 2: Drop shadow (offset down 4px, feather-light) ──
        for i in range(5):
            alpha = max(0, 28 - i * 6)
            spread = i * 2
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(
                QRectF(cx - spread * 0.3, cy + 4 - spread * 0.2, cw + spread * 0.6, ch + spread * 0.4),
                cr + spread * 0.3,
                cr + spread * 0.3,
            )

        # ── Layer 3: Contact shadow (tight, subtle) ──
        for i in range(2):
            alpha = max(0, 35 - i * 18)
            spread = i * 0.8
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(
                QRectF(cx - spread, cy + 1 - spread * 0.5, cw + spread * 2, ch + spread),
                cr + spread * 0.3,
                cr + spread * 0.3,
            )

        # ── Layer 4: Accent glow (theme-colored hint) ──
        ar, ag, ab = self._accent_color.red(), self._accent_color.green(), self._accent_color.blue()
        for i in range(4):
            alpha = max(0, 5 - i * 1)
            spread = i * 2.5
            p.setBrush(QColor(ar, ag, ab, alpha))
            p.drawRoundedRect(
                QRectF(cx - spread, cy - spread, cw + spread * 2, ch + spread * 2), cr + spread * 0.5, cr + spread * 0.5
            )

        p.end()
        self._shadow_cache = pix

    def paintEvent(self, event):
        if not self._shadow_enabled:
            return
        if self._shadow_cache is None or self._shadow_cache.size() != self.size():
            self._rebuild_shadow_cache()
        if self._shadow_cache:
            p = QPainter(self)
            p.drawPixmap(0, 0, self._shadow_cache)
            p.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._shadow_cache = None


class RoundedContainer(QWidget):
    """8-layer glass composite container — high-fidelity dark glass effect.

    Layers (all cached as single QPixmap):
    1. Base fill — gradient with adjustable alpha
    2. Noise texture — 64x64 tile, SoftLight blend
    3. Radial vignette — center→edge darkening
    4. Inner contour shadow — 4 gradient strips along edges
    5. Top specular highlight — 36px band with quadratic falloff
    6. Bottom reflection — 12px mirror at 30% of top
    7. Double glass border — outer white shimmer + inner accent glow
    8. Corner accent glow — radial gradients at 4 corners
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("appContainer")
        self.setAutoFillBackground(False)
        self._radius = 20
        self._bg_top = "#0c0d10"
        self._bg_bottom = "#101114"
        self._accent_color = QColor(20, 184, 166)
        # Glass tokens (defaults = neo-noir-glass)
        self._glass_alpha = 235
        self._glass_noise_opacity = 0.025
        self._glass_vignette_opacity = 0.06
        self._glass_highlight_opacity = 0.12
        self._glass_inner_shadow_opacity = 0.08
        # User transparency override (0.0 = theme default)
        self._user_transparency = 0.0
        # Paint cache
        self._glass_cache: QPixmap | None = None
        self._mask_enabled = True

    def set_mask_enabled(self, enabled: bool):
        """Disable the corner mask in compositor-chrome mode (compositor rounds)."""
        self._mask_enabled = enabled
        if not enabled:
            self.clearMask()
        self.update()

    def set_theme_colors(self, bg_top: str, bg_bottom: str):
        """Update container gradient colors for theme."""
        self._bg_top = bg_top
        self._bg_bottom = bg_bottom
        self._glass_cache = None
        self.update()

    def set_glass_tokens(self, tokens: dict):
        """Update all glass composite tokens from theme registry."""
        self._glass_alpha = tokens.get("glass_alpha", 235)
        self._glass_noise_opacity = tokens.get("glass_noise_opacity", 0.025)
        self._glass_vignette_opacity = tokens.get("glass_vignette_opacity", 0.06)
        self._glass_highlight_opacity = tokens.get("glass_highlight_opacity", 0.12)
        self._glass_inner_shadow_opacity = tokens.get("glass_inner_shadow_opacity", 0.08)
        self._accent_color = QColor(tokens.get("accent", "#14b8a6"))
        self._glass_cache = None
        self.update()

    def set_glass_transparency(self, value: float):
        """Set user glass transparency override. 0.0 = theme default, 1.0 = max see-through."""
        self._user_transparency = max(0.0, min(1.0, value))
        self._glass_cache = None
        self.update()

    def _effective_alpha(self) -> int:
        """Compute effective alpha: if user override > 0, use it; else use theme default."""
        if self._user_transparency > 0.001:
            return int(255 * (1.0 - self._user_transparency))
        return self._glass_alpha

    def _rebuild_glass_cache(self):
        """Composite all 8 glass layers into a single QPixmap."""
        w, h = self.width(), self.height()
        if w < 1 or h < 1:
            return
        pix = QPixmap(w, h)
        pix.fill(QColor(0, 0, 0, 0))
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0, 0, w, h)
        r = self._radius

        clip_path = QPainterPath()
        clip_path.addRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), r, r)

        # ── Layer 1: Base fill (gradient with adjustable alpha) ──
        alpha = self._effective_alpha()
        c_top = QColor(self._bg_top)
        c_top.setAlpha(alpha)
        c_bot = QColor(self._bg_bottom)
        c_bot.setAlpha(alpha)
        bg = QLinearGradient(0, 0, w, h)
        bg.setColorAt(0.0, c_top)
        bg.setColorAt(1.0, c_bot)
        p.fillPath(clip_path, QBrush(bg))

        # ── Layer 2: Noise texture (frosted glass grain) ──
        p.save()
        p.setClipPath(clip_path)
        p.setOpacity(self._glass_noise_opacity)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SoftLight)
        noise_pix = QPixmap.fromImage(_NOISE_TILE)
        for ny in range(0, h + 64, 64):
            for nx in range(0, w + 64, 64):
                p.drawPixmap(nx, ny, noise_pix)
        p.restore()

        # ── Layer 3: Radial vignette (ambient occlusion) ──
        p.save()
        p.setClipPath(clip_path)
        cx, cy = w / 2, h / 2
        max_r = max(w, h) * 0.7
        vignette = QRadialGradient(cx, cy, max_r)
        vignette.setColorAt(0.0, QColor(0, 0, 0, 0))
        vignette.setColorAt(0.6, QColor(0, 0, 0, 0))
        vignette.setColorAt(1.0, QColor(0, 0, 0, int(255 * self._glass_vignette_opacity)))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.fillPath(clip_path, QBrush(vignette))
        p.restore()

        # ── Layer 4: Inner contour shadow (4 gradient strips) ──
        p.save()
        p.setClipPath(clip_path)
        inset = 14
        sha = int(255 * self._glass_inner_shadow_opacity)
        # Top inner shadow
        top_shadow = QLinearGradient(0, 0, 0, inset)
        top_shadow.setColorAt(0.0, QColor(0, 0, 0, sha))
        top_shadow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(QRectF(0, 0, w, inset), QBrush(top_shadow))
        # Bottom inner shadow
        bot_shadow = QLinearGradient(0, h - inset, 0, h)
        bot_shadow.setColorAt(0.0, QColor(0, 0, 0, 0))
        bot_shadow.setColorAt(1.0, QColor(0, 0, 0, sha))
        p.fillRect(QRectF(0, h - inset, w, inset), QBrush(bot_shadow))
        # Left inner shadow
        left_shadow = QLinearGradient(0, 0, inset, 0)
        left_shadow.setColorAt(0.0, QColor(0, 0, 0, sha))
        left_shadow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(QRectF(0, 0, inset, h), QBrush(left_shadow))
        # Right inner shadow
        right_shadow = QLinearGradient(w - inset, 0, w, 0)
        right_shadow.setColorAt(0.0, QColor(0, 0, 0, 0))
        right_shadow.setColorAt(1.0, QColor(0, 0, 0, sha))
        p.fillRect(QRectF(w - inset, 0, inset, h), QBrush(right_shadow))
        p.restore()

        # ── Layer 5: Top specular highlight (36px band) ──
        p.save()
        p.setClipPath(clip_path)
        hl_height = 36
        hl_alpha = int(255 * self._glass_highlight_opacity)
        # Horizontal sweep
        hl_h = QLinearGradient(0, 0, w, 0)
        hl_h.setColorAt(0.0, QColor(255, 255, 255, 0))
        hl_h.setColorAt(0.2, QColor(255, 255, 255, hl_alpha // 2))
        hl_h.setColorAt(0.5, QColor(255, 255, 255, hl_alpha))
        hl_h.setColorAt(0.8, QColor(255, 255, 255, hl_alpha // 2))
        hl_h.setColorAt(1.0, QColor(255, 255, 255, 0))
        # Vertical falloff (quadratic feel via 3 stops)
        p.setOpacity(1.0)
        for yi in range(hl_height):
            t = yi / hl_height
            fade = max(0.0, 1.0 - t * t)  # quadratic falloff
            p.setOpacity(fade)
            p.fillRect(QRectF(r, yi, w - 2 * r, 1), QBrush(hl_h))
        p.restore()

        # ── Layer 6: Bottom reflection (12px mirror, 30% of top) ──
        p.save()
        p.setClipPath(clip_path)
        ref_height = 12
        ref_alpha = int(hl_alpha * 0.3)
        for yi in range(ref_height):
            t = yi / ref_height
            fade = max(0.0, t * t)  # quadratic rise
            p.setOpacity(fade * 0.3)
            ref_grad = QLinearGradient(0, 0, w, 0)
            ref_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
            ref_grad.setColorAt(0.3, QColor(255, 255, 255, ref_alpha))
            ref_grad.setColorAt(0.7, QColor(255, 255, 255, ref_alpha))
            ref_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(QRectF(r, h - ref_height + yi, w - 2 * r, 1), QBrush(ref_grad))
        p.restore()

        # ── Layer 7: Double glass border ──
        p.setOpacity(1.0)
        # Outer white shimmer
        outer_pen = QPen(QColor(255, 255, 255, 20))
        outer_pen.setWidthF(1.5)
        p.setPen(outer_pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect.adjusted(0.75, 0.75, -0.75, -0.75), r, r)
        # Inner accent glow
        ar, ag, ab = self._accent_color.red(), self._accent_color.green(), self._accent_color.blue()
        inner_pen = QPen(QColor(ar, ag, ab, 22))
        inner_pen.setWidthF(0.8)
        p.setPen(inner_pen)
        p.drawRoundedRect(rect.adjusted(2.0, 2.0, -2.0, -2.0), r - 1, r - 1)

        # ── Layer 8: Corner accent glow (radial gradients at 4 corners) ──
        p.save()
        p.setClipPath(clip_path)
        p.setPen(Qt.PenStyle.NoPen)
        corner_r = 60
        corner_alpha = 16
        corners = [
            (r, r),  # top-left
            (w - r, r),  # top-right
            (r, h - r),  # bottom-left
            (w - r, h - r),  # bottom-right
        ]
        for cx_c, cy_c in corners:
            cg = QRadialGradient(cx_c, cy_c, corner_r)
            cg.setColorAt(0.0, QColor(ar, ag, ab, corner_alpha))
            cg.setColorAt(1.0, QColor(ar, ag, ab, 0))
            p.setBrush(QBrush(cg))
            p.drawEllipse(QPointF(cx_c, cy_c), corner_r, corner_r)
        p.restore()

        p.end()
        self._glass_cache = pix

    def paintEvent(self, event):
        """Single drawPixmap blit from cached glass composite."""
        if self._glass_cache is None or self._glass_cache.size() != self.size():
            self._rebuild_glass_cache()
        if self._glass_cache:
            p = QPainter(self)
            p.drawPixmap(0, 0, self._glass_cache)
            p.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._glass_cache = None
        if not self._mask_enabled:
            return
        # Clip to rounded rect (app-chrome mode only — the compositor rounds
        # on Hyprland, and a client mask fights compositor rounding/blur)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), self._radius, self._radius)
        region = QRegion(path.toFillPolygon().toPolygon())
        self.setMask(region)


class NeoStatusBar(QWidget):
    """Neo-Noir status bar: [dot] [Status: Ready | N items]  ...spacer...  [v1.0.0]"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("neoStatusBar")
        self.setAutoFillBackground(True)
        self.setFixedHeight(28)

        # Parent-owned single-shot timer for timed status messages — replaces
        # the old unguarded QTimer.singleShot(...) lambda, which could fire
        # into the deleted status_text QLabel after close (use-after-free).
        # Qt parent ownership destroys the timer with this bar, so it can
        # never fire after the label is gone.
        self._reset_timer = QTimer(self)
        self._reset_timer.setSingleShot(True)
        self._reset_timer.timeout.connect(self._reset_status_text)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(8)

        # Status dot
        self.dot = QLabel()
        self.dot.setObjectName("statusDot")
        self.dot.setFixedSize(8, 8)
        layout.addWidget(self.dot)

        # Status text
        self.status_text = QLabel("Status: Ready")
        self.status_text.setObjectName("statusText")
        layout.addWidget(self.status_text)

        # Separator
        sep = QLabel("|")
        sep.setObjectName("statusSep")
        layout.addWidget(sep)

        # Items count
        self.items_label = QLabel("0 items")
        self.items_label.setObjectName("statusItems")
        layout.addWidget(self.items_label)

        layout.addStretch()

        # Git branch badge (hidden until the app browses inside a git repo)
        self.branch_label = QLabel()
        self.branch_label.setObjectName("statusBranch")
        self.branch_label.hide()
        layout.addWidget(self.branch_label)

        # Version (right side — ONLY version, no app name)
        from __version__ import __version__

        self.version_label = QLabel(f"v{__version__}")
        self.version_label.setObjectName("statusVersion")
        layout.addWidget(self.version_label)

    def paintEvent(self, event):
        """Paint QSS background — required for plain QWidget with WA_TranslucentBackground."""
        opt = QStyleOption()
        opt.initFrom(self)
        p = QPainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)

    def update_info(self, item_count: int = 0, selected_count: int = 0, selected_size: int = 0, current_path: str = ""):
        if selected_count > 0:
            size_str = self._format_size(selected_size)
            self.items_label.setText(f"{item_count} items | {selected_count} selected ({size_str})")
        else:
            self.items_label.setText(f"{item_count} items")

    def showMessage(self, msg: str, timeout: int = 0):
        self.status_text.setText(msg)
        if timeout > 0:
            self._reset_timer.start(timeout)

    def set_git_branch(self, branch: str | None):
        """Show the git branch badge while browsing inside a repo; hide otherwise."""
        if branch:
            self.branch_label.setText(f"git: {branch}")
            self.branch_label.show()
        else:
            self.branch_label.hide()

    def _reset_status_text(self):
        """Restore the default text when a timed status message expires."""
        try:
            self.status_text.setText("Status: Ready")
        except RuntimeError:
            # Wrapped QLabel already destroyed — nothing to reset. (Should
            # not happen: the timer dies with this widget via Qt ownership.)
            pass

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"


class UltraFinderApp(QMainWindow):
    """Main application window — frameless floating glass panel.

    Desktop-detected chrome (window-fix doctrine, Qt port):
    - compositor (Hyprland): window IS the panel — zero margin, no painted
      shadow, no corner mask; move/resize go through the compositor via
      QWindow.startSystemMove/startSystemResize (native Wayland protocols).
    - app (other desktops): transparent APP_MARGIN hosting a painted soft
      shadow; resize grabs sit on the visible panel edge.
    """

    # Edge resize grab width. In compositor mode the grab sits on the window
    # edge; in app mode it straddles the visible panel edge at APP_MARGIN.
    EDGE_MARGIN = RESIZE_GRAB_WIDTH

    def __init__(self):
        super().__init__()
        self.setWindowTitle("UltraFinder")
        self.setMinimumSize(QSize(1000, 650))
        self.resize(DEFAULT_WIDTH, DEFAULT_HEIGHT)

        # Frameless + transparent for the float effect
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)

        # Desktop-detected chrome: compositor (Hyprland) vs app-drawn
        self._chrome_mode = chrome_mode()

        # Window-level drops: external paths LOADED into the app (navigation),
        # never interpreted as copy/move operations.
        self.setAcceptDrops(True)

        # Panel radius, exposed for the Hyprland window rule (rounding).
        self.panel_radius = PANEL_RADIUS

        self._dual_pane = False
        self._show_hidden = False
        self._zoom_level = 0  # 0 = default, positive = zoomed in, negative = zoomed out
        self._base_font_size = 13  # matches QSS default
        self._font_scale = 1.0  # zoom scale factor applied to the theme QSS

        # Edge resize state
        self._resize_edge = None  # None, or combination of 'top','bottom','left','right'
        self._resize_start_pos = None
        self._resize_start_geo = None

        # Initialize settings singleton
        self._settings = Settings.instance()

        # Initialize clipboard and copy queue
        self.clipboard = FileClipboard.instance()
        self.copy_queue = CopyQueue()
        self.clipboard.paste_requested.connect(self.copy_queue.enqueue)
        self.copy_queue.operation_started.connect(self._on_copy_started)
        self.copy_queue.operation_complete.connect(self._on_copy_complete)
        self.copy_queue.operation_error.connect(self._on_copy_error)

        # Undo/redo stack for destructive file operations (rename/move/trash).
        # Operations record into it; Ctrl+Z / Ctrl+Shift+Z revert/re-apply.
        self.undo_stack = UndoStack(self)

        # Last path the status-bar git badge was computed for (cache guard).
        self._git_badge_path: str | None = None

        # Initialize workspace manager
        self._workspace_mgr = WorkspaceManager.instance()

        self._setup_ui()
        self._setup_shortcuts()

        # Apply initial theme container colors + glass tokens
        from core.themes import THEME_REGISTRY

        current_theme = self._settings.appearance.theme or "neo-noir-glass"
        tokens = THEME_REGISTRY.get(current_theme, {})
        if tokens:
            self.container.set_theme_colors(
                tokens.get("container_top", "#0c0d10"),
                tokens.get("container_bottom", "#101114"),
            )
            self.container.set_glass_tokens(tokens)
            self.shadow_frame.set_accent_color(QColor(tokens.get("accent", "#14b8a6")))

        # Apply initial glass transparency if set
        gt = self._settings.appearance.glass_transparency
        if gt > 0.001:
            self.container.set_glass_transparency(gt)

        # Connect settings signals
        self._settings.theme_changed.connect(self._apply_theme)
        self._settings.opacity_changed.connect(self._apply_opacity)
        self._settings.glass_transparency_changed.connect(self._apply_glass_transparency)
        self._settings.show_path_bar_changed.connect(self._apply_path_bar_visibility)
        self._settings.folders_on_top_changed.connect(self._apply_folders_on_top)
        self._settings.tab_display_changed.connect(self._apply_tab_display)
        self._settings.settings_changed.connect(self._apply_settings)
        # show_hidden_changed fires when the preference is toggled via Settings dialog
        self._settings.show_hidden_changed.connect(self._toggle_hidden)

        # Restore previous session
        restore_session(self)

        # Apply initial settings state
        self._apply_settings()

        # Show the git badge for wherever the session restored us to
        self._refresh_git_badge(self._active_panel().current_path())

    def _setup_ui(self):
        # Outer shadow frame — paints manual multi-layer shadows (no offscreen buffer)
        self.shadow_frame = GlassShadowFrame()
        self.shadow_frame.setMouseTracking(True)
        self.setCentralWidget(self.shadow_frame)
        # Desktop-detected chrome: on Hyprland the window IS the panel (the
        # compositor rounds + shadows it); everywhere else keep the transparent
        # margin that hosts the app-painted soft shadow.
        self.shadow_frame.set_shadow_enabled(self._chrome_mode == "app")
        margin = APP_MARGIN if self._chrome_mode == "app" else 0
        outer_layout = QVBoxLayout(self.shadow_frame)
        outer_layout.setContentsMargins(margin, margin, margin, margin)
        outer_layout.setSpacing(0)

        # Rounded container — the 8-layer "glass panel"
        self.container = RoundedContainer()
        self.container.set_mask_enabled(self._chrome_mode == "app")

        container_layout = QVBoxLayout(self.container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(0)

        # Title bar
        self.title_bar = TitleBar(parent_window=self)
        self.title_bar.about_btn.clicked.connect(self._show_about)
        self.title_bar.settings_btn.clicked.connect(self._show_preferences)
        container_layout.addWidget(self.title_bar)

        # Menu bar (proper traditional menus)
        self.menu_bar = QMenuBar()
        self.menu_bar.setObjectName("appMenuBar")
        self._build_menus()
        container_layout.addWidget(self.menu_bar)

        # App body: sidebar + file panels in a resizable splitter
        self.body_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.body_splitter.setObjectName("bodySplitter")
        self.body_splitter.setHandleWidth(2)
        self.body_splitter.setChildrenCollapsible(False)

        # Sidebar (moves to the CENTER between panes in dual-pane mode —
        # see _apply_body_layout)
        self.sidebar = Sidebar()
        self.sidebar.location_clicked.connect(self._on_sidebar_navigate)
        self.sidebar.tag_filter_requested.connect(self._on_tag_filter)
        self.body_splitter.addWidget(self.sidebar)

        # Primary file panel
        home = os.path.expanduser("~")
        self.panel1 = FilePanel(initial_path=home)
        self.panel1.pane_role = "left"
        self.body_splitter.addWidget(self.panel1)

        # Secondary panel (hidden by default; shown by dual pane / tab join)
        self.panel2 = FilePanel(initial_path=home)
        self.panel2.pane_role = "right"
        self.panel2.hide()
        self.body_splitter.addWidget(self.panel2)

        # Drop Stack (staging area — hidden by default, toggle with View menu)
        self.drop_stack = DropStack()
        self.drop_stack.setFixedWidth(220)
        self.drop_stack.hide()
        self.drop_stack.copy_requested.connect(lambda srcs, dest: self.copy_queue.enqueue(srcs, dest, "copy"))
        self.drop_stack.move_requested.connect(lambda srcs, dest: self.copy_queue.enqueue(srcs, dest, "cut"))
        self.body_splitter.addWidget(self.drop_stack)

        self._apply_body_layout()

        # Vertical splitter: body above, terminal below
        self.main_vsplit = QSplitter(Qt.Orientation.Vertical)
        self.main_vsplit.setHandleWidth(2)
        self.main_vsplit.setChildrenCollapsible(False)
        self.main_vsplit.addWidget(self.body_splitter)

        # Embedded terminal (hidden by default)
        self.terminal_panel = TerminalPanel()
        self.terminal_panel.setMinimumHeight(100)
        self.terminal_panel.hide()
        self.terminal_panel.closed.connect(self._on_terminal_closed)
        self.main_vsplit.addWidget(self.terminal_panel)

        self.main_vsplit.setStretchFactor(0, 1)
        self.main_vsplit.setStretchFactor(1, 0)
        container_layout.addWidget(self.main_vsplit, stretch=1)

        # Neo status bar
        self.status = NeoStatusBar()
        container_layout.addWidget(self.status)

        outer_layout.addWidget(self.container)

        # Connect panel signals to status bar
        self.panel1.selection_changed.connect(self._update_status)
        self.panel1.directory_changed.connect(self._update_status)
        self.panel1.directory_changed.connect(self._sync_terminal_cwd)
        self.panel1.new_window_requested.connect(self._new_window)
        self.panel1.dual_pane_requested.connect(self._toggle_dual_pane)
        self.panel1.preview_requested.connect(self._quick_look)
        self.panel2.selection_changed.connect(self._update_status)
        self.panel2.directory_changed.connect(self._update_status)
        self.panel2.preview_requested.connect(self._quick_look)
        self.panel2.dual_pane_requested.connect(self._toggle_dual_pane)

        # Tab join/move between panes + typed-path errors → status bar
        for panel in (self.panel1, self.panel2):
            panel.move_tab_requested.connect(lambda idx, p=panel: self._move_tab_to_other_pane(p, idx))
            panel.tab_drop_received.connect(lambda role, idx, p=panel: self._on_tab_drop(p, role, idx))
            panel.path_error.connect(self.status.showMessage)

    def _build_menus(self):
        """Build traditional File/Edit/View/Go menu bar."""
        # ── File ──
        file_menu = self.menu_bar.addMenu("&File")

        act = file_menu.addAction("New Tab")
        act.setShortcut(QKeySequence("Ctrl+T"))
        act.triggered.connect(self._new_tab)

        act = file_menu.addAction("Close Tab")
        act.setShortcut(QKeySequence("Ctrl+W"))
        act.triggered.connect(self._close_tab)

        act = file_menu.addAction("Reopen Closed Tab")
        act.setShortcut(QKeySequence("Ctrl+Shift+T"))
        act.triggered.connect(self._reopen_tab)

        file_menu.addSeparator()

        act = file_menu.addAction("New Window")
        act.setShortcut(QKeySequence("Ctrl+N"))
        act.triggered.connect(self._new_window)

        file_menu.addSeparator()

        act = file_menu.addAction("Quit")
        act.setShortcut(QKeySequence("Ctrl+Q"))
        act.triggered.connect(self.close)

        # ── Edit ──
        edit_menu = self.menu_bar.addMenu("&Edit")

        act = edit_menu.addAction("Undo")
        act.setShortcut(QKeySequence("Ctrl+Z"))
        act.triggered.connect(self._undo_last)

        act = edit_menu.addAction("Redo")
        act.setShortcut(QKeySequence("Ctrl+Shift+Z"))
        act.triggered.connect(self._redo_last)

        edit_menu.addSeparator()

        act = edit_menu.addAction("Cut")
        act.setShortcut(QKeySequence("Ctrl+X"))
        act.triggered.connect(self._cut)

        act = edit_menu.addAction("Copy")
        act.setShortcut(QKeySequence("Ctrl+C"))
        act.triggered.connect(self._copy)

        act = edit_menu.addAction("Paste")
        act.setShortcut(QKeySequence("Ctrl+V"))
        act.triggered.connect(self._paste)

        edit_menu.addSeparator()

        act = edit_menu.addAction("Quick Filter")
        act.setShortcut(QKeySequence("Ctrl+F"))
        act.triggered.connect(lambda: self._active_panel()._show_filter_bar())

        act = edit_menu.addAction("Stage to Drop Stack")
        act.setShortcut(QKeySequence("Ctrl+Shift+A"))
        act.triggered.connect(self._stage_to_drop_stack)

        edit_menu.addSeparator()

        act = edit_menu.addAction("Preferences...")
        act.setShortcut(QKeySequence("Ctrl+,"))
        act.triggered.connect(self._show_preferences)

        # ── View ──
        view_menu = self.menu_bar.addMenu("&View")

        act = view_menu.addAction("Icon View")
        act.setShortcut(QKeySequence("Ctrl+1"))
        act.triggered.connect(lambda: self._active_panel().set_view_mode("icon"))

        act = view_menu.addAction("List View")
        act.setShortcut(QKeySequence("Ctrl+2"))
        act.triggered.connect(lambda: self._active_panel().set_view_mode("list"))

        act = view_menu.addAction("Miller Columns")
        act.setShortcut(QKeySequence("Ctrl+3"))
        act.triggered.connect(lambda: self._active_panel().set_view_mode("miller"))

        view_menu.addSeparator()

        self._hidden_action = view_menu.addAction("Show Hidden Files")
        self._hidden_action.setShortcut(QKeySequence("Ctrl+H"))
        self._hidden_action.setCheckable(True)
        self._hidden_action.setChecked(self._show_hidden)
        self._hidden_action.triggered.connect(self._toggle_hidden)

        self._dual_pane_action = view_menu.addAction("Dual Pane")
        self._dual_pane_action.setShortcut(QKeySequence("Ctrl+Shift+D"))
        self._dual_pane_action.setCheckable(True)
        self._dual_pane_action.setChecked(self._dual_pane)
        self._dual_pane_action.triggered.connect(self._toggle_dual_pane)

        self._drop_stack_action = view_menu.addAction("Drop Stack")
        self._drop_stack_action.setShortcut(QKeySequence("Ctrl+Shift+S"))
        self._drop_stack_action.setCheckable(True)
        self._drop_stack_action.setChecked(False)
        self._drop_stack_action.triggered.connect(self._toggle_drop_stack)

        self._terminal_action = view_menu.addAction("Terminal")
        self._terminal_action.setShortcut(QKeySequence("Ctrl+`"))
        self._terminal_action.setCheckable(True)
        self._terminal_action.setChecked(False)
        self._terminal_action.triggered.connect(self._toggle_terminal)

        view_menu.addSeparator()

        act = view_menu.addAction("Zoom In")
        act.setShortcut(QKeySequence("Ctrl+="))
        act.triggered.connect(self._zoom_in)

        act = view_menu.addAction("Zoom Out")
        act.setShortcut(QKeySequence("Ctrl+-"))
        act.triggered.connect(self._zoom_out)

        act = view_menu.addAction("Reset Zoom")
        act.setShortcut(QKeySequence("Ctrl+0"))
        act.triggered.connect(self._zoom_reset)

        # ── Go ──
        go_menu = self.menu_bar.addMenu("&Go")

        act = go_menu.addAction("Back")
        act.setShortcut(QKeySequence("Alt+Left"))
        act.triggered.connect(lambda: self._active_panel()._go_back())

        act = go_menu.addAction("Forward")
        act.setShortcut(QKeySequence("Alt+Right"))
        act.triggered.connect(lambda: self._active_panel()._go_forward())

        act = go_menu.addAction("Go Up")
        act.setShortcut(QKeySequence("Alt+Up"))
        act.triggered.connect(lambda: self._active_panel()._go_up())

        act = go_menu.addAction("Home")
        act.setShortcut(QKeySequence("Alt+Home"))
        act.triggered.connect(lambda: self._active_panel().navigate_to(os.path.expanduser("~")))

        go_menu.addSeparator()

        act = go_menu.addAction("Refresh")
        act.setShortcut(QKeySequence("F5"))
        act.triggered.connect(lambda: self._active_panel().refresh_view())

        # ── Tools ──
        tools_menu = self.menu_bar.addMenu("&Tools")

        act = tools_menu.addAction("Command Palette...")
        act.setShortcut(QKeySequence("Ctrl+Shift+P"))
        act.triggered.connect(self._show_command_palette)

        act = tools_menu.addAction("Search Files && Content...")
        act.setShortcut(QKeySequence("Ctrl+Shift+F"))
        act.triggered.connect(self._show_search)

        tools_menu.addSeparator()

        act = tools_menu.addAction("Folder Compare && Sync...")
        act.triggered.connect(self._show_folder_sync)

        act = tools_menu.addAction("Batch Rename...")
        act.triggered.connect(self._show_batch_rename)

        act = tools_menu.addAction("Checksum Calculator...")
        act.triggered.connect(self._show_checksum)

        act = tools_menu.addAction("Disk Usage Analyzer...")
        act.triggered.connect(self._show_disk_usage)

        tools_menu.addSeparator()

        act = tools_menu.addAction("Save Workspace...")
        act.triggered.connect(self._save_workspace)

        act = tools_menu.addAction("Load Workspace...")
        act.triggered.connect(self._load_workspace)

        # ── Help ──
        help_menu = self.menu_bar.addMenu("&Help")

        act = help_menu.addAction("About UltraFinder")
        act.triggered.connect(self._show_about)

    def resizeEvent(self, event):
        super().resizeEvent(event)

    # ─── Edge resize for frameless window ───

    def _grab_margin(self) -> int:
        """Grab-zone depth. Compositor mode: window edge. App mode: zone
        straddles the visible panel edge (APP_MARGIN) so the grab sits on
        the edge the user actually sees, not inside the shadow margin."""
        if self._chrome_mode == "compositor":
            return RESIZE_GRAB_WIDTH
        return APP_MARGIN + RESIZE_GRAB_WIDTH

    def _edge_at(self, pos: QPoint) -> str:
        """Return edge/corner string based on mouse position relative to window."""
        m = self._grab_margin()
        rect = self.rect()
        edge = ""
        if pos.y() <= m:
            edge += "top"
        elif pos.y() >= rect.height() - m:
            edge += "bottom"
        if pos.x() <= m:
            edge += "left"
        elif pos.x() >= rect.width() - m:
            edge += "right"
        return edge

    def _start_system_resize(self, edge: str) -> bool:
        """Ask the compositor/WM to run a native interactive resize.

        This is the Qt analog of the doctrine's 'native resize' mode and the
        ONLY way resize works on native Wayland (clients cannot setGeometry
        themselves). Returns False when the platform can't do it (offscreen,
        some X11 WMs) — caller falls back to manual geometry math."""
        w = self.windowHandle()
        if w is None:
            return False
        edges = Qt.Edge(0)
        if "top" in edge:
            edges |= Qt.Edge.TopEdge
        if "bottom" in edge:
            edges |= Qt.Edge.BottomEdge
        if "left" in edge:
            edges |= Qt.Edge.LeftEdge
        if "right" in edge:
            edges |= Qt.Edge.RightEdge
        if edges == Qt.Edge(0):
            return False
        try:
            return bool(w.startSystemResize(edges))
        except RuntimeError:
            return False

    def _cursor_for_edge(self, edge: str):
        """Return the appropriate cursor for a resize edge."""
        cursors = {
            "top": Qt.CursorShape.SizeVerCursor,
            "bottom": Qt.CursorShape.SizeVerCursor,
            "left": Qt.CursorShape.SizeHorCursor,
            "right": Qt.CursorShape.SizeHorCursor,
            "topleft": Qt.CursorShape.SizeFDiagCursor,
            "bottomright": Qt.CursorShape.SizeFDiagCursor,
            "topright": Qt.CursorShape.SizeBDiagCursor,
            "bottomleft": Qt.CursorShape.SizeBDiagCursor,
        }
        return cursors.get(edge, Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            edge = self._edge_at(event.pos())
            if edge:
                if self._start_system_resize(edge):
                    # Compositor runs the interactive resize loop natively.
                    event.accept()
                    return
                # Manual fallback (offscreen / WMs without native resize)
                self._resize_edge = edge
                self._resize_start_pos = event.globalPosition().toPoint()
                self._resize_start_geo = self.geometry()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._resize_edge and self._resize_start_pos:
            # Active resize drag
            delta = event.globalPosition().toPoint() - self._resize_start_pos
            geo = QRect(self._resize_start_geo)
            min_w, min_h = self.minimumWidth(), self.minimumHeight()

            if "right" in self._resize_edge:
                geo.setRight(geo.right() + delta.x())
            if "bottom" in self._resize_edge:
                geo.setBottom(geo.bottom() + delta.y())
            if "left" in self._resize_edge:
                new_left = geo.left() + delta.x()
                if geo.right() - new_left >= min_w:
                    geo.setLeft(new_left)
            if "top" in self._resize_edge:
                new_top = geo.top() + delta.y()
                if geo.bottom() - new_top >= min_h:
                    geo.setTop(new_top)

            # Enforce minimum size
            if geo.width() < min_w:
                geo.setWidth(min_w)
            if geo.height() < min_h:
                geo.setHeight(min_h)

            self.setGeometry(geo)
            event.accept()
            return

        # Hover — update cursor based on edge proximity
        edge = self._edge_at(event.pos())
        if edge:
            self.setCursor(self._cursor_for_edge(edge))
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._resize_edge:
            self._resize_edge = None
            self._resize_start_pos = None
            self._resize_start_geo = None
            self.unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # ─── External drag & drop (Folio / Nautilus / CLI) ───
    # Doctrine: dropping a folder (or file) from the system file manager onto
    # the window LOADS that path into the app — same as the picker button.
    # The app must NOT navigate away, blank out, or perform any copy/move as
    # a side effect; copy/move stay explicit (clipboard paste, Drop Stack
    # buttons, folder sync). We therefore always propose CopyAction for
    # hover feedback and never read proposedActions as an instruction.

    def _local_drop_paths(self, event) -> list[str]:
        mime = event.mimeData()
        if not mime.hasUrls():
            return []
        paths = []
        for url in mime.urls():
            if url.isLocalFile():
                path = url.toLocalFile()
                if path and os.path.exists(path):
                    paths.append(path)
        return paths

    def dragEnterEvent(self, event):
        if self._local_drop_paths(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        event.ignore()

    def dragMoveEvent(self, event):
        if self._local_drop_paths(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        event.ignore()

    def dropEvent(self, event):
        paths = self._local_drop_paths(event)
        if not paths:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

        # Resolve BEFORE any await-free heavy work: first folder wins, else
        # navigate to the file's parent and select it (file-manager semantics).
        folder = next((p for p in paths if os.path.isdir(p)), None)
        panel = self._active_panel()
        if folder:
            panel.navigate_to(folder)
            self.status.showMessage(f"Opened {os.path.basename(folder) or folder}", 3000)
            return
        target = paths[0]
        parent = os.path.dirname(target) or target
        panel.navigate_to(parent)
        panel._auto_select_item(os.path.basename(target))
        self.status.showMessage(f"Opened {os.path.basename(target)}", 3000)

    # ─── Zoom (Ctrl+=/Ctrl+-/Ctrl+0) ───

    def _zoom_in(self):
        if self._zoom_level < 10:
            self._zoom_level += 1
            self._apply_zoom()

    def _zoom_out(self):
        if self._zoom_level > -5:
            self._zoom_level -= 1
            self._apply_zoom()

    def _zoom_reset(self):
        self._zoom_level = 0
        self._apply_zoom()

    def _apply_zoom(self):
        """Apply font zoom by REGENERATING the theme QSS with a font scale.

        Root-cause fix (2026-12-15): the theme stylesheet sets explicit px
        font sizes on every widget, and a stylesheet beats the application
        font — the old application-font-only zoom had no visible effect on
        any themed widget. Zoom now scales the stylesheet itself.
        """
        new_size = self._base_font_size + self._zoom_level
        new_size = max(8, min(24, new_size))  # clamp 8-24px
        self._font_scale = new_size / self._base_font_size
        font = QApplication.instance().font()
        font.setPixelSize(new_size)
        QApplication.instance().setFont(font)
        from core.themes import generate_qss

        theme = self._settings.appearance.theme or "neo-noir-glass"
        QApplication.instance().setStyleSheet(generate_qss(theme, font_scale=self._font_scale))
        self.status.showMessage(f"Zoom: {new_size}px", 2000)

    def _setup_shortcuts(self):
        """Set up extra keyboard shortcuts not covered by the menu bar."""
        # Ctrl++ as additional zoom-in binding (Ctrl+= is in menu)
        act = QAction(self)
        act.setShortcut(QKeySequence("Ctrl++"))
        act.triggered.connect(self._zoom_in)
        self.addAction(act)

    def _active_panel(self) -> FilePanel:
        """Return the currently focused file panel."""
        if self._dual_pane and self.panel2.hasFocus():
            return self.panel2
        if self._dual_pane:
            focus = QApplication.focusWidget()
            widget = focus
            while widget:
                if widget is self.panel2:
                    return self.panel2
                widget = widget.parent() if hasattr(widget, "parent") and callable(widget.parent) else None
        return self.panel1

    def _on_sidebar_navigate(self, path: str):
        self._active_panel().navigate_to(path)

    def _on_tag_filter(self, tag_name: str):
        """Handle sidebar tag click — show tagged files in current directory."""
        from core.file_tags import get_tagged_files

        panel = self._active_panel()
        current = panel.current_path()
        tagged = get_tagged_files(current, tag_name)
        if tagged:
            # Show count in status bar
            count = len(tagged)
            self.status.showMessage(
                f"Found {count} file{'s' if count != 1 else ''} tagged '{tag_name}' in {os.path.basename(current)}"
            )
        else:
            self.status.showMessage(f"No files tagged '{tag_name}' in {os.path.basename(current)}")

    def _toggle_dual_pane(self, checked: bool):
        self._set_dual_pane(checked, follow_panel1=checked)

    def _set_dual_pane(self, on: bool, follow_panel1: bool = True):
        """Show/hide the second pane and re-layout the body.

        When follow_panel1 is set (plain toggle), the second pane starts at
        the first pane's folder. Tab moves/joins pass follow_panel1=False so
        the moved tab keeps its own folder.
        """
        self._dual_pane = on
        self.panel2.setVisible(on)
        if on and follow_panel1:
            self.panel2.navigate_to(self.panel1.current_path())
        self._apply_body_layout()
        if hasattr(self, "_dual_pane_action"):
            self._dual_pane_action.setChecked(on)

    def _apply_body_layout(self):
        """Order the body splitter for the current pane mode.

        Single pane: [sidebar | panel1 | drop stack].
        Dual pane:   [panel1 | sidebar | panel2 | drop stack] — the favorites/
        locations/tags sidebar sits BETWEEN the two panes.
        """
        s = self.body_splitter
        if self._dual_pane:
            order = [self.panel1, self.sidebar, self.panel2, self.drop_stack]
        else:
            order = [self.sidebar, self.panel1, self.panel2, self.drop_stack]
        for i, widget in enumerate(order):
            s.insertWidget(i, widget)
        self.panel2.setVisible(self._dual_pane)
        wanted = {
            id(self.sidebar): 180,
            id(self.panel1): 500,
            id(self.panel2): 500,
            id(self.drop_stack): 120,
        }
        visible = [w for w in order if not w.isHidden()]
        s.setSizes([wanted[id(w)] for w in visible])
        for i, widget in enumerate(order):
            s.setStretchFactor(i, 1 if widget in (self.panel1, self.panel2) else 0)

    def _move_tab_to_other_pane(self, src: FilePanel, index: int):
        """Move a tab into the other pane; turns on split view (centered
        sidebar) if it is not already on. Each pane keeps at least one tab."""
        other = self.panel2 if src is self.panel1 else self.panel1
        was_dual = self._dual_pane
        if not was_dual:
            self._set_dual_pane(True, follow_panel1=False)
        tab = src.take_tab(index)
        if tab is None:
            self.status.showMessage("A pane needs at least one tab", 3000)
            if not was_dual:
                self._set_dual_pane(False, follow_panel1=False)
            return
        other.receive_tab(tab)
        other.setFocus()

    def _on_tab_drop(self, target: FilePanel, src_role: str, src_index: int):
        """A tab was dragged onto `target`'s tab bar from the other pane."""
        src = self.panel1 if src_role == "left" else self.panel2
        if src is target:
            return
        self._move_tab_to_other_pane(src, src_index)

    def _toggle_hidden(self, checked: bool):
        self._show_hidden = checked
        self.panel1.toggle_hidden_files()
        if self._dual_pane:
            self.panel2.toggle_hidden_files()

    def _toggle_drop_stack(self, checked: bool):
        """Toggle the Drop Stack panel visibility."""
        if checked:
            self.drop_stack.show()
        else:
            self.drop_stack.hide()

    def _toggle_terminal(self, checked: bool):
        """Toggle the embedded terminal panel."""
        if checked:
            self.terminal_panel.show()
            self.terminal_panel.start(cwd=self._active_panel().current_path())
            self.main_vsplit.setSizes([600, 200])
        else:
            self.terminal_panel.stop()
            self.terminal_panel.hide()

    def _on_terminal_closed(self):
        """Called when terminal close button is clicked."""
        self._terminal_action.setChecked(False)

    def _sync_terminal_cwd(self):
        """Sync terminal working directory with the active file panel."""
        if self.terminal_panel.isVisible():
            self.terminal_panel.change_directory(self._active_panel().current_path())

    def _stage_to_drop_stack(self):
        """Add selected files to the Drop Stack."""
        paths = self._active_panel()._get_selected_paths()
        if paths:
            self.drop_stack.add_paths(paths)
            # Auto-show if hidden
            if not self.drop_stack.isVisible():
                self.drop_stack.show()
                self._drop_stack_action.setChecked(True)
            self.status.showMessage(f"Staged {len(paths)} item(s) to Drop Stack", 3000)

    def _new_tab(self):
        self._active_panel().add_tab()

    def _close_tab(self):
        self._active_panel().close_current_tab()

    def _reopen_tab(self):
        self._active_panel().reopen_closed_tab()

    def _new_window(self):
        new_win = UltraFinderApp()
        new_win.show()

    def _cut(self):
        panel = self._active_panel()
        paths = panel._get_selected_paths()
        if paths:
            self.clipboard.cut(paths)

    def _copy(self):
        panel = self._active_panel()
        paths = panel._get_selected_paths()
        if paths:
            self.clipboard.copy(paths)

    def _paste(self):
        panel = self._active_panel()
        self.clipboard.paste(panel.current_path())

    def _undo_last(self):
        """Ctrl+Z — revert the most recent recorded file operation."""
        if not self.undo_stack.can_undo:
            self.status.showMessage("Nothing to undo", 2000)
            return
        try:
            op = self.undo_stack.undo()
        except (OSError, RuntimeError) as exc:
            self.status.showMessage(f"Undo failed: {exc}", 5000)
            return
        self.status.showMessage(f"Undo {op.kind}: {os.path.basename(op.src) or op.src} restored", 3000)
        self._active_panel().refresh_view()

    def _redo_last(self):
        """Ctrl+Shift+Z — re-apply the most recently undone operation."""
        if not self.undo_stack.can_redo:
            self.status.showMessage("Nothing to redo", 2000)
            return
        try:
            op = self.undo_stack.redo()
        except (OSError, RuntimeError) as exc:
            self.status.showMessage(f"Redo failed: {exc}", 5000)
            return
        self.status.showMessage(f"Redo {op.kind}: {os.path.basename(op.dest) or op.dest}", 3000)
        self._active_panel().refresh_view()

    def _on_copy_started(self, desc: str):
        self.status.showMessage(desc, 5000)

    def _on_copy_complete(self):
        self.status.showMessage("Operation complete", 3000)
        self.panel1.refresh_view()
        if self._dual_pane:
            self.panel2.refresh_view()

    def _on_copy_error(self, path: str, error: str):
        self.status.showMessage(f"Error copying {path}: {error}", 5000)

    def _update_status(self):
        panel = self._active_panel()
        info = panel.get_selection_info()
        self.status.update_info(
            item_count=info.get("total", 0),
            selected_count=info.get("selected", 0),
            selected_size=info.get("size", 0),
            current_path=info.get("path", ""),
        )
        self._refresh_git_badge(panel.current_path())

    def _refresh_git_badge(self, path: str):
        """Update the status-bar git branch badge for *path*.

        Runs off the GUI thread: find_repo_root is pure os.path walking, the
        capped git subprocess happens on a daemon thread inside
        get_git_status_async, and the result is marshalled back through a
        queued signal — a slow or wedged repo can never freeze navigation.
        The path guard drops stale replies and keeps selection changes from
        re-running it at all.
        """
        if path == self._git_badge_path:
            return
        self._git_badge_path = path
        self.status.set_git_branch(None)  # optimistic clear; re-set on reply

        relay = _GitBadgeRelay(self)
        self._git_badge_relay = relay  # keep alive until the reply lands

        def _apply(info: dict | None) -> None:
            if path != self._git_badge_path or not info:
                return
            self.status.set_git_branch(info.get("branch"))

        relay.status_ready.connect(_apply)
        get_git_status_async(path, relay.status_ready.emit)

    def _quick_look(self, path: str):
        """Spacebar Quick Look popup for list/icon view modes."""
        from widgets.preview_panel import PreviewPanel

        if hasattr(self, "_ql_dialog") and self._ql_dialog and self._ql_dialog.isVisible():
            self._ql_dialog.close()
            self._ql_dialog = None
            return

        from PyQt6.QtWidgets import QDialog, QVBoxLayout

        dlg = QDialog(self)
        dlg.setWindowTitle(os.path.basename(path))
        dlg.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        dlg.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        dlg.setFixedSize(420, 500)

        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(0, 0, 0, 0)

        preview = PreviewPanel()
        preview.setMinimumWidth(400)
        preview.setMaximumWidth(420)
        preview.setVisible(True)
        preview.preview_path(path)
        layout.addWidget(preview)

        dlg.setStyleSheet(f"""
            QDialog {{ background: {self._current_theme().get("bg_card", "#141518")}; border: 1px solid rgba(255,255,255,0.1); border-radius: 14px; }}
        """)

        dlg.keyPressEvent = lambda e: dlg.close() if e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Escape) else None
        dlg.show()
        self._ql_dialog = dlg

    def _current_theme(self) -> dict:
        from core.themes import get_theme
        return get_theme(self._settings.appearance.theme)

    def _show_command_palette(self):
        commands = build_commands(self)
        palette = CommandPalette(commands, parent=self)
        palette.command_executed.connect(lambda name: self.status.showMessage(f"Command: {name}", 2000))
        palette.exec()

    def _save_workspace(self):
        from PyQt6.QtWidgets import QInputDialog

        name, ok = QInputDialog.getText(self, "Save Workspace", "Workspace name:")
        if ok and name.strip():
            self._workspace_mgr.save(name.strip(), self)
            self.status.showMessage(f"Workspace '{name.strip()}' saved", 3000)

    def _load_workspace(self):
        from PyQt6.QtWidgets import QInputDialog, QMessageBox

        names = self._workspace_mgr.list_workspaces()
        if not names:
            QMessageBox.information(self, "Workspaces", "No saved workspaces found.")
            return
        name, ok = QInputDialog.getItem(self, "Load Workspace", "Select workspace:", names, 0, False)
        if ok and name:
            self._workspace_mgr.load(name, self)
            self.status.showMessage(f"Workspace '{name}' loaded", 3000)

    def _show_folder_sync(self):
        from dialogs.folder_sync_dialog import FolderSyncDialog

        left = self.panel1.current_path()
        right = self.panel2.current_path() if self._dual_pane else ""
        dlg = FolderSyncDialog(left_path=left, right_path=right, parent=self)
        dlg.exec()

    def _show_batch_rename(self):
        from dialogs.batch_rename_dialog import BatchRenameDialog

        panel = self._active_panel()
        paths = panel._get_selected_paths()
        if paths:
            dlg = BatchRenameDialog(paths, parent=self)
            if dlg.exec():
                panel.refresh_view()

    def _show_checksum(self):
        from dialogs.checksum_dialog import ChecksumDialog

        panel = self._active_panel()
        paths = [p for p in panel._get_selected_paths() if os.path.isfile(p)]
        if paths:
            dlg = ChecksumDialog(paths, parent=self)
            dlg.exec()
        else:
            self.status.showMessage("Select one or more files first", 3000)

    def _show_disk_usage(self):
        from dialogs.disk_usage_dialog import DiskUsageDialog

        path = self._active_panel().current_path()
        dlg = DiskUsageDialog(path, parent=self)
        dlg.exec()

    def _show_search(self):
        """Ctrl+Shift+F — recursive file & content search in the active panel."""
        from dialogs.search_dialog import SearchDialog

        panel = self._active_panel()
        dlg = SearchDialog(root_path=panel.current_path(), parent=self)
        dlg.navigate_requested.connect(self._on_search_navigate)
        dlg.exec()

    def _on_search_navigate(self, path: str):
        """Jump the active panel to a search result.

        Folders are opened directly; files land in their parent folder with
        the file selected (same semantics as external drops).
        """
        panel = self._active_panel()
        if os.path.isdir(path):
            panel.navigate_to(path)
            self.status.showMessage(f"Opened {os.path.basename(path) or path}", 3000)
            return
        parent = os.path.dirname(path) or path
        panel.navigate_to(parent)
        panel._auto_select_item(os.path.basename(path))
        self.status.showMessage(f"Opened {os.path.basename(path)}", 3000)

    def _show_about(self):
        from dialogs.about_dialog import AboutDialog

        dlg = AboutDialog(parent=self)
        dlg.exec()

    def _show_preferences(self):
        from dialogs.settings_dialog import SettingsDialog

        dlg = SettingsDialog(parent=self)
        dlg.exec()

    def _apply_theme(self, theme: str):
        from core.themes import THEME_REGISTRY, build_palette, generate_qss

        app = QApplication.instance()

        # Apply dark palette if dark theme, otherwise reset to system default
        palette = build_palette(theme)
        if palette:
            app.setPalette(palette)
        else:
            app.setPalette(app.style().standardPalette())

        # Update container paint colors + glass tokens
        tokens = THEME_REGISTRY.get(theme, {})
        if tokens:
            self.container.set_theme_colors(
                tokens.get("container_top", "#0c0d10"),
                tokens.get("container_bottom", "#101114"),
            )
            self.container.set_glass_tokens(tokens)
            self.shadow_frame.set_accent_color(QColor(tokens.get("accent", "#14b8a6")))

        # Generate QSS from theme engine (fall back to file) — keep the
        # current zoom scale so switching themes doesn't reset zoom.
        if theme in THEME_REGISTRY:
            app.setStyleSheet(generate_qss(theme, font_scale=self._font_scale))
        else:
            theme_path = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "..", "resources", "themes", f"{theme}.qss"
            )
            if os.path.exists(theme_path):
                with open(theme_path, "r") as f:
                    app.setStyleSheet(f.read())
            else:
                app.setStyleSheet("")

    def _apply_opacity(self, opacity: float):
        self.setWindowOpacity(opacity)

    def _apply_glass_transparency(self, value: float):
        self.container.set_glass_transparency(value)

    def _apply_path_bar_visibility(self, visible: bool):
        self.panel1.path_bar.setVisible(visible)
        if self._dual_pane:
            self.panel2.path_bar.setVisible(visible)

    def _apply_folders_on_top(self, enabled: bool):
        for panel in [self.panel1, self.panel2]:
            panel.miller.set_folders_on_top(enabled)
            panel.list.set_folders_on_top(enabled)
            panel.icon.set_folders_on_top(enabled)

    def _apply_tab_display(self):
        s = self._settings
        show_index = s.appearance.show_tab_index or s.tabs.show_tab_index
        expand = s.appearance.expand_tabs or s.tabs.expand_tabs_to_fill
        for panel in [self.panel1, self.panel2]:
            panel.tab_bar.setExpanding(expand)
            panel.update_tab_labels(show_index)

    def _apply_settings(self):
        s = self._settings
        self.setWindowOpacity(s.appearance.window_opacity)
        self.panel1.path_bar.setVisible(s.features.show_path_bar)
        if self._dual_pane:
            self.panel2.path_bar.setVisible(s.features.show_path_bar)

    def closeEvent(self, event):
        save_session(self)
        self.copy_queue.shutdown()
        # Stop folder-size walks and tear the worker pool down without
        # waiting, so the executor's non-daemon threads can never block
        # process exit (shutdown() also cancels in-flight walks).
        get_dir_size_manager().shutdown(wait=False)
        super().closeEvent(event)
