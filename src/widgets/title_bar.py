"""Custom frameless title bar — Neo-Noir Glass Monitor design system."""

import math
import os

from PyQt6.QtCore import QPoint, QPointF, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QMouseEvent, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QStyle, QStyleOption, QWidget


def _outline_icon(kind: str, color: str = "#9aa0aa", size: int = 18) -> QIcon:
    """Stroke-outline icons for the flat title-bar actions (info, settings).

    Painted — not font glyphs — so they render as clean outlines on every
    machine instead of filled emoji-style symbols.
    """
    px = QPixmap(size, size)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(1.4)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    c = size / 2
    if kind == "info":
        p.drawEllipse(QPointF(c, c), 6.2, 6.2)  # outline circle
        p.drawPoint(QPointF(c, c - 2.6))  # i-dot (round pen cap)
        p.drawLine(QPointF(c, c + 0.4), QPointF(c, c + 3.6))  # i-stem
    elif kind == "settings":
        p.drawEllipse(QPointF(c, c), 2.6, 2.6)  # inner ring
        p.drawEllipse(QPointF(c, c), 4.6, 4.6)  # outer ring
        for i in range(8):
            a = math.radians(i * 45)
            r1, r2 = 5.6, 7.4
            p.drawLine(
                QPointF(c + r1 * math.cos(a), c + r1 * math.sin(a)),
                QPointF(c + r2 * math.cos(a), c + r2 * math.sin(a)),
            )
    p.end()
    return QIcon(px)


class TitleBar(QWidget):
    """Custom title bar: [Icon] [AppName] [Tagline] ...spacer... [About] [Settings] [Min] [Max] [Close]"""

    def __init__(self, parent_window, parent=None):
        super().__init__(parent)
        self.setObjectName("titleBar")
        self.setAutoFillBackground(True)
        self.setFixedHeight(48)
        self._parent_window = parent_window
        self._drag_pos = None
        self._system_move_started = False
        self._press_pos = None

        self._setup_ui()

    def paintEvent(self, event):
        """Paint QSS background — required for plain QWidget with WA_TranslucentBackground."""
        opt = QStyleOption()
        opt.initFrom(self)
        p = QPainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 12, 0)
        layout.setSpacing(0)

        # App icon
        self.app_icon = QLabel()
        self.app_icon.setFixedSize(22, 22)
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "icon-titlebar.png")
        if os.path.exists(icon_path):
            pixmap = QPixmap(icon_path).scaled(
                22, 22, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            self.app_icon.setPixmap(pixmap)
        layout.addWidget(self.app_icon)
        layout.addSpacing(10)

        # App name
        self.app_name = QLabel("UltraFinder")
        self.app_name.setObjectName("titleBarAppName")
        layout.addWidget(self.app_name)
        layout.addSpacing(10)

        # Tagline
        self.tagline = QLabel("File Explorer for Linux")
        self.tagline.setObjectName("titleBarTagline")
        layout.addWidget(self.tagline)

        # Spacer
        layout.addStretch(1)

        # --- FLAT action icons (About + Settings) grouped tight — outline style ---
        self.about_btn = QPushButton()
        self.about_btn.setIcon(_outline_icon("info"))
        self.about_btn.setIconSize(QSize(18, 18))
        self.about_btn.setObjectName("titleBarAction")
        self.about_btn.setToolTip("About")
        self.about_btn.setFixedSize(24, 24)
        self.about_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.about_btn.setText("")
        layout.addWidget(self.about_btn)

        layout.addSpacing(2)

        self.settings_btn = QPushButton()
        self.settings_btn.setIcon(_outline_icon("settings"))
        self.settings_btn.setIconSize(QSize(18, 18))
        self.settings_btn.setObjectName("titleBarAction")
        self.settings_btn.setToolTip("Preferences")
        self.settings_btn.setFixedSize(24, 24)
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.setText("")
        layout.addWidget(self.settings_btn)

        # 10px gap between action icons and window controls
        layout.addSpacing(10)

        # --- CIRCULAR window controls (28px, inline style to override platform theme) ---
        ctrl_style = """
            QPushButton {
                background: rgba(255, 255, 255, 0.10);
                border: 1px solid rgba(255, 255, 255, 0.10);
                border-radius: 14px;
                min-width: 28px; max-width: 28px;
                min-height: 28px; max-height: 28px;
                color: rgba(200, 200, 220, 0.8);
                font-size: 12px;
                font-weight: bold;
                padding: 0px;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.20);
                border-color: rgba(255, 255, 255, 0.18);
                color: #f0f0f5;
            }
        """
        close_style = """
            QPushButton {
                background: rgba(255, 255, 255, 0.10);
                border: 1px solid rgba(255, 255, 255, 0.10);
                border-radius: 14px;
                min-width: 28px; max-width: 28px;
                min-height: 28px; max-height: 28px;
                color: rgba(200, 200, 220, 0.8);
                font-size: 12px;
                font-weight: bold;
                padding: 0px;
            }
            QPushButton:hover {
                background: #ff4466;
                border-color: #ff4466;
                color: #ffffff;
            }
        """

        self.min_btn = QPushButton("\u2500")
        self.min_btn.setFixedSize(28, 28)
        self.min_btn.setFlat(True)
        self.min_btn.setToolTip("Minimize")
        self.min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.min_btn.setStyleSheet(ctrl_style)
        self.min_btn.clicked.connect(self._on_minimize)
        layout.addWidget(self.min_btn)

        layout.addSpacing(6)

        self.max_btn = QPushButton("\u25a1")
        self.max_btn.setFixedSize(28, 28)
        self.max_btn.setFlat(True)
        self.max_btn.setToolTip("Maximize")
        self.max_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.max_btn.setStyleSheet(ctrl_style)
        self.max_btn.clicked.connect(self._on_maximize)
        layout.addWidget(self.max_btn)

        layout.addSpacing(6)

        self.close_btn = QPushButton("\u2715")
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.setFlat(True)
        self.close_btn.setToolTip("Close")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setStyleSheet(close_style)
        self.close_btn.clicked.connect(self._on_close)
        layout.addWidget(self.close_btn)

    def _on_minimize(self):
        # Qt minimize is suppressed on Hyprland (no compositor minimize);
        # route through Omarchy's own controls, targeted by PID+class.
        if self._parent_window._chrome_mode == "compositor":
            from core.hyprland_window import minimize

            if minimize():
                return
        self._parent_window.showMinimized()

    def _on_maximize(self):
        # Qt maximize requests are suppressed by Omarchy; use the desktop's
        # own dispatcher (PID+class targeted) in compositor mode.
        if self._parent_window._chrome_mode == "compositor":
            from core.hyprland_window import toggle_maximize

            if toggle_maximize():
                return
        if self._parent_window.isMaximized():
            self._parent_window.showNormal()
        else:
            self._parent_window.showMaximized()

    def _on_close(self):
        self._parent_window.close()

    # --- Window drag handling ---
    # Native Wayland (and most X11 WMs) own window placement: a frameless
    # client cannot move() itself. Doctrine port: drag requests go through
    # QWindow.startSystemMove (xdg_toplevel.move / _NET_WM_MOVERESIZE); the
    # manual offset math below is the fallback for platforms where the
    # compositor declines (e.g. offscreen test runs).

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self._parent_window.frameGeometry().topLeft()
            self._press_pos = event.globalPosition().toPoint()
            self._system_move_started = False
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent):
        if not (self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton):
            return

        # Un-maximize on drag (past a threshold so a click doesn't toggle)
        if self._parent_window.isMaximized():
            if self._press_pos is None or (event.globalPosition().toPoint() - self._press_pos).manhattanLength() < 8:
                event.accept()
                return
            self._parent_window.showNormal()
            # Keep the cursor on the title bar after un-maximize
            self._drag_pos = QPoint(self.width() // 2, 24)

        if self._system_move_started:
            event.accept()
            return

        w = self._parent_window.windowHandle()
        if w is not None and w.startSystemMove():
            # Compositor runs the interactive move loop from here on.
            self._system_move_started = True
            event.accept()
            return

        # Fallback: client-side move (offscreen / no compositor support)
        self._parent_window.move(event.globalPosition().toPoint() - self._drag_pos)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent):
        self._drag_pos = None
        self._press_pos = None
        self._system_move_started = False
        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_maximize()
