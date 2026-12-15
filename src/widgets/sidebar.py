"""Sidebar with Favorites, Bookmark Groups, Locations, Network, and Tags sections.

Features:
- Drag folders from file views to add custom favorites
- Right-click rename/remove on custom favorites
- Bookmark Groups with collapsible categories
- Network section with GVFS and fstab mount detection
- Functional tag clicking (emits tag_filter_requested)
"""

import os

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QInputDialog,
    QMenu,
    QMessageBox,
    QStyle,
    QStyleOption,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.portal_dialogs import get_existing_directory
from core.settings import Settings

# Role constants for item data
ROLE_PATH = Qt.ItemDataRole.UserRole
ROLE_TYPE = Qt.ItemDataRole.UserRole + 1  # "default", "custom", "section", "tag", "network", "group", "group_item", "trash"
ROLE_GROUP = Qt.ItemDataRole.UserRole + 2  # Group name for group items

# XDG trash location shown as the Trash quick-access entry
TRASH_FILES_DIR = os.path.expanduser("~/.local/share/Trash/files")


class _DropTreeWidget(QTreeWidget):
    """QTreeWidget subclass that properly accepts folder drops for favorites."""

    folder_dropped = pyqtSignal(str)  # Emits the dropped folder path

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                path = url.toLocalFile()
                if path and os.path.isdir(path):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        if not event.mimeData().hasUrls():
            event.ignore()
            return
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path and os.path.isdir(path):
                self.folder_dropped.emit(path)
        event.acceptProposedAction()


class Sidebar(QWidget):
    """File manager sidebar with bookmarks, locations, network, and tags."""

    location_clicked = pyqtSignal(str)
    tag_filter_requested = pyqtSignal(str)  # Emits tag name (e.g. "red")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setAutoFillBackground(True)
        self.setMinimumWidth(120)
        self.setMaximumWidth(350)
        self.resize(180, self.height())
        self._setup_ui()

    def paintEvent(self, event):
        """Paint QSS background — required for plain QWidget with WA_TranslucentBackground."""
        opt = QStyleOption()
        opt.initFrom(self)
        p = QPainter(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setSpacing(0)

        self.tree = _DropTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setIndentation(12)
        self.tree.setIconSize(QSize(16, 16))
        self.tree.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tree.setObjectName("sidebarTree")
        self.tree.setDragDropMode(QTreeWidget.DragDropMode.DropOnly)
        self.tree.itemClicked.connect(self._on_item_clicked)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._on_context_menu)
        self.tree.folder_dropped.connect(self._on_folder_dropped)

        self._populate()
        layout.addWidget(self.tree)

    def _populate(self):
        self.tree.clear()
        home = os.path.expanduser("~")

        # ── FAVORITES ──
        self._add_section("FAVORITES")
        self._add_item("Home", home, "user-home", item_type="default")
        self._add_item("Desktop", os.path.join(home, "Desktop"), "user-desktop", item_type="default")
        self._add_item("Documents", os.path.join(home, "Documents"), "folder-documents", item_type="default")
        self._add_item("Downloads", os.path.join(home, "Downloads"), "folder-download", item_type="default")
        self._add_item("Music", os.path.join(home, "Music"), "folder-music", item_type="default")
        self._add_item("Pictures", os.path.join(home, "Pictures"), "folder-pictures", item_type="default")
        self._add_item("Videos", os.path.join(home, "Videos"), "folder-videos", item_type="default")
        self._add_item("Trash", TRASH_FILES_DIR, "user-trash", item_type="trash")

        # Custom favorites from settings
        settings = Settings.instance()
        for fav in settings.data.custom_favorites:
            label = fav.get("label", "")
            path = fav.get("path", "")
            if label and path:
                self._add_item(label, path, "folder", item_type="custom")

        # ── BOOKMARK GROUPS ──
        for group in settings.data.bookmark_groups:
            group_name = group.get("name", "")
            if not group_name:
                continue
            expanded = group.get("expanded", True)
            self._add_bookmark_group(group_name, group.get("bookmarks", []), expanded)

        # ── LOCATIONS ──
        self._add_section("LOCATIONS")
        self._add_item("Computer", "/", "computer")
        self._add_item("Filesystem", "/", "drive-harddisk")
        self._add_item("Trash", os.path.expanduser("~/.local/share/Trash/files"), "user-trash")

        # Detect mounted volumes under /media/$USER/
        user = os.environ.get("USER", "")
        user_media = f"/media/{user}" if user else ""
        if user_media and os.path.exists(user_media):
            try:
                for mount in sorted(os.listdir(user_media)):
                    full = os.path.join(user_media, mount)
                    if os.path.isdir(full):
                        self._add_item(mount, full, "drive-removable-media")
            except PermissionError:
                pass

        # Detect volumes under /media/ (not user-specific, e.g. ZFS pools)
        if os.path.exists("/media"):
            try:
                for entry in sorted(os.listdir("/media")):
                    full = os.path.join("/media", entry)
                    if entry != user and os.path.isdir(full) and not os.path.islink(full):
                        # Check if it's a mount point (different device than parent)
                        try:
                            if os.stat(full).st_dev != os.stat("/media").st_dev:
                                self._add_item(entry, full, "drive-harddisk")
                        except OSError:
                            pass
            except PermissionError:
                pass

        # ── NETWORK ──
        self._add_network_section()

        # ── TAGS ──
        self._add_section("TAGS")
        tag_colors = [
            ("Red", "#FF3B30"),
            ("Orange", "#FF9500"),
            ("Yellow", "#FFCC00"),
            ("Green", "#34C759"),
            ("Blue", "#007AFF"),
            ("Purple", "#AF52DE"),
            ("Gray", "#8E8E93"),
        ]
        for name, color in tag_colors:
            self._add_tag_item(name, color)

    def _add_network_section(self):
        """Detect and add GVFS network mounts and fstab network shares."""
        network_mounts = []

        # 1. GVFS FUSE mounts: /run/user/UID/gvfs/
        uid = os.getuid()
        gvfs_path = f"/run/user/{uid}/gvfs"
        if os.path.isdir(gvfs_path):
            try:
                for entry in sorted(os.listdir(gvfs_path)):
                    full = os.path.join(gvfs_path, entry)
                    if os.path.isdir(full):
                        # Parse GVFS mount name: smb-share:server=host,share=name
                        label = self._parse_gvfs_name(entry)
                        network_mounts.append((label, full))
            except PermissionError:
                pass

        # 2. Check /mnt/ for fstab network mounts (CIFS/NFS)
        if os.path.isdir("/mnt"):
            try:
                for entry in sorted(os.listdir("/mnt")):
                    full = os.path.join("/mnt", entry)
                    if os.path.isdir(full):
                        try:
                            # Only include if it's a mount point
                            if os.stat(full).st_dev != os.stat("/mnt").st_dev:
                                network_mounts.append((entry, full))
                        except OSError:
                            pass
            except PermissionError:
                pass

        # 3. Try GIO VolumeMonitor for display names (optional — PyGObject)
        gio_mounts = self._get_gio_network_mounts()
        if gio_mounts:
            # Merge: prefer GIO display names over parsed names; add GIO
            # mounts that aren't already listed.
            for label, path in gio_mounts:
                if not any(m[1] == path for m in network_mounts):
                    network_mounts.append((label, path))

        if network_mounts:
            self._add_section("NETWORK")
            for label, path in network_mounts:
                self._add_item(label, path, "folder-remote", item_type="network")

    @staticmethod
    def _parse_gvfs_name(entry: str) -> str:
        """Parse a GVFS FUSE directory name into a human-readable label.

        Examples:
            'smb-share:server=macpro51.local,share=mpraid' -> 'mpraid on macpro51.local'
            'sftp:host=192.168.1.1' -> 'sftp://192.168.1.1'
            'ftp:host=example.com' -> 'ftp://example.com'
        """
        if ":" not in entry:
            return entry

        proto, params_str = entry.split(":", 1)
        params = {}
        for part in params_str.split(","):
            if "=" in part:
                k, v = part.split("=", 1)
                params[k] = v

        if proto == "smb-share" and "share" in params:
            server = params.get("server", "")
            share = params["share"]
            return f"{share} on {server}" if server else share
        elif "host" in params:
            host = params["host"]
            return f"{proto}://{host}"

        return entry

    @staticmethod
    def _get_gio_network_mounts() -> list[tuple[str, str]]:
        """Try to enumerate network mounts via GIO VolumeMonitor.

        Returns [(display_name, mount_path), ...] or empty list if PyGObject unavailable.
        """
        try:
            import gi

            gi.require_version("Gio", "2.0")
            from gi.repository import Gio

            results = []
            vm = Gio.VolumeMonitor.get()
            for mount in vm.get_mounts():
                root = mount.get_root()
                path = root.get_path()
                if not path:
                    continue
                uri = root.get_uri() or ""
                # Only include network mounts (smb://, nfs://, ftp://, sftp://)
                if any(uri.startswith(p) for p in ("smb://", "nfs://", "ftp://", "sftp://", "afp://")):
                    results.append((mount.get_name(), path))
            return results
        except Exception:
            return []

    # ── Tree item builders ──

    def _add_section(self, title: str):
        item = QTreeWidgetItem(self.tree)
        item.setText(0, title)
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        item.setData(0, ROLE_PATH, None)
        item.setData(0, ROLE_TYPE, "section")

    def _add_item(self, label: str, path: str, icon_name: str, item_type: str = "default"):
        item = QTreeWidgetItem(self.tree)
        item.setText(0, f"  {label}")
        item.setData(0, ROLE_PATH, path)
        item.setData(0, ROLE_TYPE, item_type)

        icon = QIcon.fromTheme(icon_name)
        if not icon.isNull():
            item.setIcon(0, icon)

    def _add_bookmark_group(self, name: str, bookmarks: list, expanded: bool = True):
        """Add a collapsible bookmark group with child items."""
        group_item = QTreeWidgetItem(self.tree)
        group_item.setText(0, f"  📂 {name}")
        group_item.setData(0, ROLE_PATH, None)
        group_item.setData(0, ROLE_TYPE, "group")
        group_item.setData(0, ROLE_GROUP, name)
        group_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)

        for bm in bookmarks:
            label = bm.get("label", "")
            path = bm.get("path", "")
            if label and path:
                child = QTreeWidgetItem(group_item)
                child.setText(0, f"  {label}")
                child.setData(0, ROLE_PATH, path)
                child.setData(0, ROLE_TYPE, "group_item")
                child.setData(0, ROLE_GROUP, name)
                icon = QIcon.fromTheme("folder")
                if not icon.isNull():
                    child.setIcon(0, icon)

        group_item.setExpanded(expanded)

    def _add_tag_item(self, name: str, color: str):
        item = QTreeWidgetItem(self.tree)
        item.setText(0, f"  {name}")
        item.setData(0, ROLE_PATH, f"tag:{name.lower()}")
        item.setData(0, ROLE_TYPE, "tag")

        # Create colored dot icon
        pixmap = QPixmap(12, 12)
        pixmap.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QBrush(QColor(color)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(1, 1, 10, 10)
        painter.end()
        item.setIcon(0, QIcon(pixmap))

    # ── Click handler ──

    def _on_item_clicked(self, item: QTreeWidgetItem, column: int):
        path = item.data(0, ROLE_PATH)
        if not path:
            return
        if path.startswith("tag:"):
            tag_name = path.split(":", 1)[1]
            self.tag_filter_requested.emit(tag_name)
        else:
            if item.data(0, ROLE_TYPE) == "trash":
                # Create the XDG trash files directory on demand, then navigate.
                try:
                    os.makedirs(path, exist_ok=True)
                except OSError as e:
                    QMessageBox.warning(self, "Error", f"Could not create Trash folder: {e}")
                    return
            self.location_clicked.emit(path)

    # ── Context menu (right-click) ──

    def _on_context_menu(self, pos):
        item = self.tree.itemAt(pos)
        menu = QMenu(self)

        if not item:
            # Right-click on empty space — offer to create a group
            create_group = menu.addAction("New Bookmark Group...")
            action = menu.exec(self.tree.viewport().mapToGlobal(pos))
            if action == create_group:
                self._create_bookmark_group()
            return

        item_type = item.data(0, ROLE_TYPE)

        if item_type == "custom":
            rename_action = menu.addAction("Rename")
            remove_action = menu.addAction("Remove from Favorites")
            menu.addSeparator()
            # Offer to move to a group
            settings = Settings.instance()
            if settings.data.bookmark_groups:
                move_menu = menu.addMenu("Move to Group")
                for group in settings.data.bookmark_groups:
                    g_name = group.get("name", "")
                    if g_name:
                        act = move_menu.addAction(g_name)
                        act.setData(g_name)

            action = menu.exec(self.tree.viewport().mapToGlobal(pos))
            if action == rename_action:
                self._rename_favorite(item)
            elif action == remove_action:
                self._remove_favorite(item)
            elif action and action.data():
                self._move_to_group(item, action.data())

        elif item_type == "group":
            rename_action = menu.addAction("Rename Group")
            add_action = menu.addAction("Add Current Folder...")
            delete_action = menu.addAction("Delete Group")

            action = menu.exec(self.tree.viewport().mapToGlobal(pos))
            if action == rename_action:
                self._rename_group(item)
            elif action == add_action:
                self._add_to_group_dialog(item)
            elif action == delete_action:
                self._delete_group(item)

        elif item_type == "group_item":
            rename_action = menu.addAction("Rename")
            remove_action = menu.addAction("Remove from Group")

            action = menu.exec(self.tree.viewport().mapToGlobal(pos))
            if action == rename_action:
                self._rename_group_item(item)
            elif action == remove_action:
                self._remove_from_group(item)

        elif item_type == "section":
            # Section header — offer to create a group if it's FAVORITES
            if item.text(0) == "FAVORITES":
                create_group = menu.addAction("New Bookmark Group...")
                action = menu.exec(self.tree.viewport().mapToGlobal(pos))
                if action == create_group:
                    self._create_bookmark_group()

    def _rename_favorite(self, item: QTreeWidgetItem):
        """Rename a custom favorite via input dialog."""
        old_label = item.text(0).strip()
        path = item.data(0, ROLE_PATH)
        new_label, ok = QInputDialog.getText(self, "Rename Favorite", "New name:", text=old_label)
        if ok and new_label.strip():
            item.setText(0, f"  {new_label.strip()}")
            self._update_favorites_in_settings(path, new_label.strip())

    def _remove_favorite(self, item: QTreeWidgetItem):
        """Remove a custom favorite from sidebar and settings."""
        path = item.data(0, ROLE_PATH)
        index = self.tree.indexOfTopLevelItem(item)
        if index >= 0:
            self.tree.takeTopLevelItem(index)
        self._remove_favorite_from_settings(path)

    # ── Bookmark group management ──

    def _create_bookmark_group(self):
        """Create a new empty bookmark group."""
        name, ok = QInputDialog.getText(self, "New Bookmark Group", "Group name:")
        if ok and name.strip():
            name = name.strip()
            settings = Settings.instance()
            settings.data.bookmark_groups.append({"name": name, "bookmarks": [], "expanded": True})
            settings.save()
            self._populate()

    def _rename_group(self, item: QTreeWidgetItem):
        """Rename a bookmark group."""
        old_name = item.data(0, ROLE_GROUP)
        new_name, ok = QInputDialog.getText(self, "Rename Group", "New name:", text=old_name)
        if ok and new_name.strip():
            new_name = new_name.strip()
            settings = Settings.instance()
            for group in settings.data.bookmark_groups:
                if group.get("name") == old_name:
                    group["name"] = new_name
                    break
            settings.save()
            self._populate()

    def _delete_group(self, item: QTreeWidgetItem):
        """Delete a bookmark group."""
        name = item.data(0, ROLE_GROUP)
        settings = Settings.instance()
        settings.data.bookmark_groups = [g for g in settings.data.bookmark_groups if g.get("name") != name]
        settings.save()
        self._populate()

    def _add_to_group_dialog(self, group_item: QTreeWidgetItem):
        """Add a folder to a group via the portal folder picker."""
        path = get_existing_directory(self, "Add Folder to Group")
        if path:
            label = os.path.basename(path) or path
            group_name = group_item.data(0, ROLE_GROUP)
            settings = Settings.instance()
            for group in settings.data.bookmark_groups:
                if group.get("name") == group_name:
                    group["bookmarks"].append({"label": label, "path": path})
                    break
            settings.save()
            self._populate()

    def _rename_group_item(self, item: QTreeWidgetItem):
        """Rename a bookmark within a group."""
        old_label = item.text(0).strip()
        path = item.data(0, ROLE_PATH)
        group_name = item.data(0, ROLE_GROUP)
        new_label, ok = QInputDialog.getText(self, "Rename Bookmark", "New name:", text=old_label)
        if ok and new_label.strip():
            settings = Settings.instance()
            for group in settings.data.bookmark_groups:
                if group.get("name") == group_name:
                    for bm in group["bookmarks"]:
                        if bm.get("path") == path:
                            bm["label"] = new_label.strip()
                            break
                    break
            settings.save()
            self._populate()

    def _remove_from_group(self, item: QTreeWidgetItem):
        """Remove a bookmark from its group."""
        path = item.data(0, ROLE_PATH)
        group_name = item.data(0, ROLE_GROUP)
        settings = Settings.instance()
        for group in settings.data.bookmark_groups:
            if group.get("name") == group_name:
                group["bookmarks"] = [bm for bm in group["bookmarks"] if bm.get("path") != path]
                break
        settings.save()
        self._populate()

    def _move_to_group(self, item: QTreeWidgetItem, group_name: str):
        """Move a custom favorite into a bookmark group."""
        label = item.text(0).strip()
        path = item.data(0, ROLE_PATH)

        # Remove from custom favorites
        self._remove_favorite(item)

        # Add to group
        settings = Settings.instance()
        for group in settings.data.bookmark_groups:
            if group.get("name") == group_name:
                group["bookmarks"].append({"label": label, "path": path})
                break
        settings.save()
        self._populate()

    # ── Drag and Drop — accept folder drops into favorites ──

    def _on_folder_dropped(self, path: str):
        """Handle a folder dropped onto the sidebar tree."""
        label = os.path.basename(path) or path
        if not self._is_favorite(path):
            self._add_custom_favorite(label, path)

    def _is_favorite(self, path: str) -> bool:
        """Check if a path is already in the sidebar."""
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if item.data(0, ROLE_PATH) == path:
                return True
        return False

    def _add_custom_favorite(self, label: str, path: str):
        """Add a custom favorite to the sidebar and persist to settings."""
        # Find the insertion point — after the last item before LOCATIONS section
        insert_index = None
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if item.data(0, ROLE_TYPE) == "section" and item.text(0) == "LOCATIONS":
                insert_index = i
                break

        # Create the tree widget item
        new_item = QTreeWidgetItem()
        new_item.setText(0, f"  {label}")
        new_item.setData(0, ROLE_PATH, path)
        new_item.setData(0, ROLE_TYPE, "custom")
        icon = QIcon.fromTheme("folder")
        if not icon.isNull():
            new_item.setIcon(0, icon)

        if insert_index is not None:
            self.tree.insertTopLevelItem(insert_index, new_item)
        else:
            self.tree.addTopLevelItem(new_item)

        # Persist to settings
        settings = Settings.instance()
        settings.data.custom_favorites.append({"label": label, "path": path})
        settings.save()

    # ── Settings persistence helpers ──

    def _update_favorites_in_settings(self, path: str, new_label: str):
        """Update a custom favorite's label in settings."""
        settings = Settings.instance()
        for fav in settings.data.custom_favorites:
            if fav.get("path") == path:
                fav["label"] = new_label
                break
        settings.save()

    def _remove_favorite_from_settings(self, path: str):
        """Remove a custom favorite from settings."""
        settings = Settings.instance()
        settings.data.custom_favorites = [f for f in settings.data.custom_favorites if f.get("path") != path]
        settings.save()

    # ── Public methods ──

    def refresh_mounts(self):
        """Rebuild the sidebar to pick up new mounts."""
        self._populate()
