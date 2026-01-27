"""Status bar showing item count and selection info."""

from PyQt6.QtWidgets import QLabel, QStatusBar


class UltraStatusBar(QStatusBar):
    """Status bar with item count, selection size, and current path."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ultraStatusBar")

        self.item_label = QLabel("0 items")
        self.selection_label = QLabel("")
        self.path_label = QLabel("")

        self.addWidget(self.item_label)
        self.addWidget(self.selection_label)
        self.addPermanentWidget(self.path_label)

    def update_info(self, item_count: int = 0, selected_count: int = 0, selected_size: int = 0, current_path: str = ""):
        self.item_label.setText(f"{item_count} items")

        if selected_count > 0:
            size_str = self._format_size(selected_size)
            self.selection_label.setText(f"  |  {selected_count} selected ({size_str})")
        else:
            self.selection_label.setText("")

        # Truncate long paths
        display_path = current_path
        if len(display_path) > 60:
            display_path = "…" + display_path[-57:]
        self.path_label.setText(display_path)

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        from utils import format_size

        return format_size(size_bytes)
