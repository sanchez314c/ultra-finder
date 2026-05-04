"""About dialog — Neo-Noir Glass Monitor style."""

import os
import webbrowser

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class AboutDialog(QDialog):
    """Glass modal About dialog."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("aboutDialog")
        self.setWindowTitle("About UltraFinder")
        self.setFixedSize(420, 380)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._setup_ui()

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        # Modal card
        modal = QWidget()
        modal.setObjectName("aboutModal")
        modal_layout = QVBoxLayout(modal)
        modal_layout.setContentsMargins(32, 24, 32, 24)
        modal_layout.setSpacing(8)
        modal_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Close button (top-right)
        close_row = QHBoxLayout()
        close_row.addStretch()
        close_btn = QPushButton("\u2715")
        close_btn.setObjectName("aboutCloseBtn")
        close_btn.setFixedSize(28, 28)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.close)
        close_row.addWidget(close_btn)
        modal_layout.addLayout(close_row)

        # App icon — use high-res icon from resources/icons/
        icon_label = QLabel()
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # src/dialogs/ → src/ → project root
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_candidates = [
            os.path.join(project_root, "resources", "icons", "ultrafinder-icon-128.png"),
            os.path.join(project_root, "resources", "icons", "ultrafinder-icon-256.png"),
            os.path.join(project_root, "resources", "icons", "ultrafinder-icon-64.png"),
            os.path.join(project_root, "resources", "icons", "icon.png"),
        ]
        for icon_path in icon_candidates:
            if os.path.exists(icon_path):
                pixmap = QPixmap(icon_path).scaled(
                    72, 72, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
                icon_label.setPixmap(pixmap)
                break
        icon_label.setFixedSize(72, 72)
        icon_label.setStyleSheet("border-radius: 14px;")
        modal_layout.addWidget(icon_label, alignment=Qt.AlignmentFlag.AlignCenter)

        modal_layout.addSpacing(8)

        # App name
        name_label = QLabel("UltraFinder")
        name_label.setObjectName("aboutAppName")
        name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        modal_layout.addWidget(name_label)

        # Version
        from __version__ import __version__

        version_label = QLabel(f"v{__version__}")
        version_label.setObjectName("aboutVersion")
        version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        modal_layout.addWidget(version_label)

        modal_layout.addSpacing(4)

        # Description
        desc = QLabel("The ultimate file manager for Linux.\nInspired by XtraFinder for macOS.")
        desc.setObjectName("aboutDesc")
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setWordWrap(True)
        modal_layout.addWidget(desc)

        modal_layout.addSpacing(4)

        # License
        license_label = QLabel("MIT License | Jason Paul Michaels")
        license_label.setObjectName("aboutLicense")
        license_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        modal_layout.addWidget(license_label)

        modal_layout.addSpacing(8)

        # GitHub badge button
        github_btn = QPushButton("  GitHub")
        github_btn.setObjectName("aboutGithubBtn")
        github_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        github_btn.clicked.connect(lambda: webbrowser.open("https://github.com/sanchez314c/ultrafinder"))
        modal_layout.addWidget(github_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        modal_layout.addSpacing(4)

        # Email
        email_label = QLabel("software@jasonpaulmichaels.co")
        email_label.setObjectName("aboutEmail")
        email_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        modal_layout.addWidget(email_label)

        outer.addWidget(modal)

    def mousePressEvent(self, event):
        # Close on click outside modal
        if event.button() == Qt.MouseButton.LeftButton:
            self.close()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        super().keyPressEvent(event)
