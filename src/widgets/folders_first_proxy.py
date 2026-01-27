"""Sort proxy model that keeps folders above files with hidden file toggle."""

import fnmatch

from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel
from PyQt6.QtGui import QFileSystemModel

from core.settings import Settings


class FoldersFirstProxy(QSortFilterProxyModel):
    """Proxy that sorts directories before files, then alphabetically.
    Supports toggling hidden file visibility, folders_on_top setting,
    and quick filter by name pattern."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._show_hidden = False
        self._folders_on_top = Settings.instance().features.folders_on_top
        self._name_filter = ""  # Quick filter pattern (glob or substring)

    def set_name_filter(self, pattern: str):
        """Set a quick filter pattern (glob or substring). Empty = no filter."""
        if self._name_filter != pattern:
            self._name_filter = pattern
            self.invalidateFilter()

    def set_show_hidden(self, show: bool):
        """Toggle hidden file visibility and refresh."""
        if self._show_hidden != show:
            self._show_hidden = show
            self.invalidateFilter()

    def show_hidden(self) -> bool:
        return self._show_hidden

    def set_folders_on_top(self, enabled: bool):
        """Toggle folders-first sorting."""
        if self._folders_on_top != enabled:
            self._folders_on_top = enabled
            self.invalidate()

    def lessThan(self, left: QModelIndex, right: QModelIndex) -> bool:
        source_model = self.sourceModel()
        if not isinstance(source_model, QFileSystemModel):
            return super().lessThan(left, right)

        if self._folders_on_top:
            left_is_dir = source_model.isDir(left)
            right_is_dir = source_model.isDir(right)

            # Directories always come first
            if left_is_dir and not right_is_dir:
                return True
            if not left_is_dir and right_is_dir:
                return False

        # Same type: sort by the current sort column
        sort_col = self.sortColumn()
        if sort_col == 0:
            # Name: case-insensitive
            left_name = source_model.fileName(left).lower()
            right_name = source_model.fileName(right).lower()
            return left_name < right_name
        elif sort_col == 1:
            # Size
            left_size = source_model.size(left)
            right_size = source_model.size(right)
            return left_size < right_size
        else:
            # Date or other: use default
            return super().lessThan(left, right)

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        """Filter hidden files based on toggle state."""
        source_model = self.sourceModel()
        if not isinstance(source_model, QFileSystemModel):
            return True

        index = source_model.index(source_row, 0, source_parent)
        name = source_model.fileName(index)

        # Hide dotfiles unless show_hidden is enabled
        if not self._show_hidden and name.startswith("."):
            return False

        # Quick filter by name pattern
        if self._name_filter:
            pattern = self._name_filter.lower()
            name_lower = name.lower()
            # If pattern contains glob chars, use fnmatch; otherwise substring
            if any(c in pattern for c in "*?["):
                if not fnmatch.fnmatch(name_lower, pattern):
                    return False
            else:
                if pattern not in name_lower:
                    return False

        return True
