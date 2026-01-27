"""Clickable breadcrumb path bar."""

import os

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QStyle, QStyleOption, QWidget


class PathBar(QWidget):
    """Breadcrumb-style path navigation bar."""

    path_clicked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("pathBar")
        self.setAutoFillBackground(True)
        self.setFixedHeight(28)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(8, 2, 8, 2)
        self._layout.setSpacing(2)
        self._current_path = ""

    def paintEvent(self, event):
        """Paint QSS background — required for plain QWidget with WA_TranslucentBackground."""
        opt = QStyleOption()
        opt.initFrom(self)
        p = QPainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)

    def set_path(self, path: str):
        """Update the breadcrumb display for the given path."""
        self._current_path = path

        # Clear existing widgets
        while self._layout.count():
            child = self._layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        # Build breadcrumbs
        parts = path.split(os.sep)
        accumulated = ""

        for i, part in enumerate(parts):
            if not part:
                # Root
                accumulated = "/"
                part_display = "/"
            else:
                accumulated = os.path.join(accumulated, part)
                part_display = part

            # Replace home dir with ~
            home = os.path.expanduser("~")
            if accumulated == home:
                part_display = "~"
            elif accumulated.startswith(home + os.sep) and i == len(home.split(os.sep)) - 1:
                continue  # Skip intermediate home path parts

            btn = QPushButton(part_display)
            btn.setObjectName("pathButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFlat(True)
            btn.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            btn.setFixedHeight(22)

            # Capture accumulated path for the lambda
            target = accumulated
            btn.clicked.connect(lambda checked, p=target: self.path_clicked.emit(p))
            self._layout.addWidget(btn)

            # Add separator (except for last)
            if i < len(parts) - 1:
                sep = QLabel("›")
                sep.setObjectName("pathSeparator")
                sep.setFixedWidth(12)
                sep.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self._layout.addWidget(sep)

        # Push everything left
        self._layout.addStretch()
