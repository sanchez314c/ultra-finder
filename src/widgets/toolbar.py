"""Navigation toolbar for file panels — macOS Finder-style."""

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import QButtonGroup, QHBoxLayout, QLineEdit, QSizePolicy, QToolBar, QToolButton, QWidget

import os


def _text_btn(text: str, obj_name: str, tooltip: str = "", checkable: bool = False, font_size: int = 15) -> QToolButton:
    """Create a text-based tool button with consistent sizing."""
    btn = QToolButton()
    btn.setText(text)
    btn.setObjectName(obj_name)
    btn.setToolTip(tooltip)
    btn.setCheckable(checkable)
    btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
    font = btn.font()
    font.setPixelSize(font_size)
    btn.setFont(font)
    return btn


class PanelToolbar(QToolBar):
    """Toolbar with navigation buttons and view mode toggles — macOS Finder style."""

    path_submitted = pyqtSignal(str)
    path_error = pyqtSignal(str)
    back_clicked = pyqtSignal()
    forward_clicked = pyqtSignal()
    up_clicked = pyqtSignal()
    view_mode_changed = pyqtSignal(str)  # "miller", "list", "icon"
    search_clicked = pyqtSignal()
    search_text_changed = pyqtSignal(str)
    hidden_toggled = pyqtSignal(bool)
    new_window_clicked = pyqtSignal()
    dual_pane_toggled = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("panelToolbar")
        self.setAutoFillBackground(True)
        self.setMovable(False)
        self.setIconSize(QSize(16, 16))
        self.setContentsMargins(0, 0, 0, 0)
        self.setFixedHeight(34)

        self._setup_actions()

    def _setup_actions(self):
        # ── Navigation: ‹  ›  ∧ ──
        self.btn_back = _text_btn("\u2039", "navBtn", "Back (Alt+Left)", font_size=18)
        self.btn_back.clicked.connect(self.back_clicked.emit)
        self.addWidget(self.btn_back)

        self.btn_forward = _text_btn("\u203a", "navBtn", "Forward (Alt+Right)", font_size=18)
        self.btn_forward.clicked.connect(self.forward_clicked.emit)
        self.addWidget(self.btn_forward)

        self.btn_up = _text_btn("\u2227", "navBtn", "Go Up (Alt+Up)", font_size=14)
        self.btn_up.clicked.connect(self.up_clicked.emit)
        self.addWidget(self.btn_up)

        # ── Typed-path entry: type a path, Enter navigates there ──
        self.path_field = QLineEdit()
        self.path_field.setObjectName("pathField")
        self.path_field.setPlaceholderText("/  type a path \u23ce")
        self.path_field.setFixedWidth(230)
        self.path_field.setClearButtonEnabled(True)
        self.path_field.returnPressed.connect(self._emit_path)
        self.addWidget(self.path_field)

        self._add_spacer(10)

        # ── View mode segmented group ──
        seg = QWidget()
        seg.setObjectName("viewModeSegment")
        seg_lay = QHBoxLayout(seg)
        seg_lay.setContentsMargins(3, 3, 3, 3)
        seg_lay.setSpacing(0)

        self.btn_icon_view = _text_btn("\u2b1a\u2b1a", "segBtn", "Icon View (Ctrl+1)", checkable=True, font_size=11)
        self.btn_icon_view.setText("\u25a6")  # dotted square — grid
        font = self.btn_icon_view.font()
        font.setPixelSize(16)
        self.btn_icon_view.setFont(font)
        self.btn_icon_view.clicked.connect(lambda: self.view_mode_changed.emit("icon"))
        seg_lay.addWidget(self.btn_icon_view)

        self.btn_list_view = _text_btn("\u2630", "segBtn", "List View (Ctrl+2)", checkable=True, font_size=16)
        self.btn_list_view.clicked.connect(lambda: self.view_mode_changed.emit("list"))
        seg_lay.addWidget(self.btn_list_view)

        self.btn_miller_view = _text_btn("\u2af6", "segBtn", "Miller Columns (Ctrl+3)", checkable=True, font_size=16)
        self.btn_miller_view.setChecked(True)
        self.btn_miller_view.clicked.connect(lambda: self.view_mode_changed.emit("miller"))
        seg_lay.addWidget(self.btn_miller_view)

        self._view_group = QButtonGroup(self)
        self._view_group.setExclusive(True)
        self._view_group.addButton(self.btn_icon_view)
        self._view_group.addButton(self.btn_list_view)
        self._view_group.addButton(self.btn_miller_view)

        self.addWidget(seg)

        self._add_spacer(10)

        # ── Hidden files toggle: ⊘ (circled slash = filtered/hidden) ──
        self.btn_hidden = _text_btn("\u2298", "navBtn", "Show Hidden Files (Ctrl+H)", checkable=True, font_size=16)
        self.btn_hidden.clicked.connect(self.hidden_toggled.emit)
        self.addWidget(self.btn_hidden)

        self._add_spacer(4)

        # ── Dual pane toggle: ▥ (vertical split) ──
        self.btn_dual_pane = _text_btn("\u25a5", "navBtn", "Dual Pane (Ctrl+Shift+D)", checkable=True, font_size=16)
        self.btn_dual_pane.clicked.connect(self.dual_pane_toggled.emit)
        self.addWidget(self.btn_dual_pane)

        self._add_spacer(4)

        # ── New window: ⧉ (overlapping squares) ──
        self.btn_new_window = _text_btn("\u29c9", "navBtn", "New Window (Ctrl+N)", font_size=15)
        self.btn_new_window.clicked.connect(self.new_window_clicked.emit)
        self.addWidget(self.btn_new_window)

        # Push search to right
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.addWidget(spacer)

        # ── Search field ──
        self.search_field = QLineEdit()
        self.search_field.setObjectName("toolbarSearch")
        self.search_field.setPlaceholderText("\U0001f50d Search")
        self.search_field.setFixedWidth(180)
        self.search_field.setFixedHeight(24)
        self.search_field.setClearButtonEnabled(True)
        self.search_field.textChanged.connect(self.search_text_changed.emit)
        self.search_field.returnPressed.connect(self.search_clicked.emit)
        self.addWidget(self.search_field)

        self._add_spacer(6)

    def _emit_path(self):
        text = self.path_field.text().strip()
        if not text:
            return
        expanded = os.path.expanduser(text)
        if os.path.isdir(expanded):
            self.path_submitted.emit(expanded)
            self.path_field.clear()
        else:
            self.path_error.emit(f"No such folder: {text}")

    def focus_path_field(self):
        self.path_field.setFocus()
        self.path_field.selectAll()

    def _add_spacer(self, width: int):
        s = QWidget()
        s.setFixedWidth(width)
        self.addWidget(s)

    def set_active_view(self, mode: str):
        """Update which view mode button appears active."""
        self.btn_icon_view.setChecked(mode == "icon")
        self.btn_list_view.setChecked(mode == "list")
        self.btn_miller_view.setChecked(mode == "miller")

    def set_nav_enabled(self, back: bool, forward: bool, up: bool):
        """Enable/disable navigation buttons based on history state."""
        self.btn_back.setEnabled(back)
        self.btn_forward.setEnabled(forward)
        self.btn_up.setEnabled(up)
