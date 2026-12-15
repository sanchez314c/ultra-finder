"""Context menu with XtraFinder-style commands."""

import os
import shlex
import shutil
import subprocess

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QInputDialog, QMenu, QMessageBox

from core.archive_ops import ArchiveError, ArchiveTraversalError, create_archive, extract_archive
from core.clipboard import FileClipboard
from core.file_tags import TAG_COLORS, get_tag, remove_tag, set_tag
from core.portal_dialogs import get_existing_directory, get_save_file_name
from core.settings import Settings
from core.trash_undo import move_to_trash


def _is_visible(key: str) -> bool:
    """Check if a context menu item is visible per settings."""
    s = Settings.instance()
    item = s.context_menu.get(key, {})
    return item.get("visible", True)


def build_context_menu(path: str, current_dir: str, parent=None) -> QMenu:
    """Build a context menu for the given path.

    Args:
        path: The file/folder that was right-clicked (or current_dir if empty space)
        current_dir: The directory currently being viewed
        parent: Parent widget
    """
    menu = QMenu(parent)
    clipboard = FileClipboard.instance()
    is_file = os.path.isfile(path)
    is_dir = os.path.isdir(path)
    is_on_item = path != current_dir

    # === Open ===
    if is_on_item and _is_visible("open"):
        if is_file:
            open_action = menu.addAction(QIcon.fromTheme("document-open"), "Open")
            open_action.triggered.connect(lambda: _open_file(path))

            if _is_visible("open_with"):
                open_with = menu.addAction("Open With...")
                open_with.triggered.connect(lambda: _open_with(path, parent))
        elif is_dir:
            open_action = menu.addAction(QIcon.fromTheme("folder-open"), "Open")
            open_action.triggered.connect(lambda: _open_dir(path, parent))

            if _is_visible("open_in_new_tab"):
                open_tab = menu.addAction(QIcon.fromTheme("tab-new"), "Open in New Tab")
                open_tab.triggered.connect(lambda: _open_in_new_tab(path, parent))

        menu.addSeparator()

    # === Cut / Copy / Paste ===
    if is_on_item:
        if _is_visible("cut"):
            cut_action = menu.addAction(QIcon.fromTheme("edit-cut"), "Cut")
            cut_action.setShortcut("Ctrl+X")
            cut_action.triggered.connect(lambda: clipboard.cut([path]))

        if _is_visible("copy"):
            copy_action = menu.addAction(QIcon.fromTheme("edit-copy"), "Copy")
            copy_action.setShortcut("Ctrl+C")
            copy_action.triggered.connect(lambda: clipboard.copy([path]))

    if clipboard.has_content() and _is_visible("paste"):
        paste_action = menu.addAction(QIcon.fromTheme("edit-paste"), "Paste")
        paste_action.setShortcut("Ctrl+V")
        paste_action.triggered.connect(lambda: clipboard.paste(current_dir))

    menu.addSeparator()

    # === Copy Path submenu ===
    if is_on_item and _is_visible("copy_path"):
        path_menu = menu.addMenu(QIcon.fromTheme("edit-copy"), "Copy Path")

        copy_posix = path_menu.addAction("POSIX Path")
        copy_posix.triggered.connect(lambda: QApplication.clipboard().setText(path))

        copy_terminal = path_menu.addAction("Terminal Path (escaped)")
        copy_terminal.triggered.connect(lambda: QApplication.clipboard().setText(shlex.quote(path)))

        copy_name = path_menu.addAction("Filename Only")
        copy_name.triggered.connect(lambda: QApplication.clipboard().setText(os.path.basename(path)))

        copy_dir = path_menu.addAction("Parent Directory")
        copy_dir.triggered.connect(lambda: QApplication.clipboard().setText(os.path.dirname(path)))

        menu.addSeparator()

    # === Move to / Copy to ===
    if is_on_item:
        if _is_visible("move_to"):
            move_to = menu.addAction(QIcon.fromTheme("go-next"), "Move to...")
            move_to.triggered.connect(lambda: _move_to(path, parent))

        if _is_visible("copy_to"):
            copy_to = menu.addAction(QIcon.fromTheme("edit-copy"), "Copy to...")
            copy_to.triggered.connect(lambda: _copy_to(path, parent))

        menu.addSeparator()

    # === New File / New Folder ===
    if _is_visible("new_file"):
        new_file = menu.addAction(QIcon.fromTheme("document-new"), "New File")
        new_file.triggered.connect(lambda: _new_file(current_dir, parent))

    if _is_visible("new_folder"):
        new_folder = menu.addAction(QIcon.fromTheme("folder-new"), "New Folder")
        new_folder.triggered.connect(lambda: _new_folder(current_dir, parent))

    menu.addSeparator()

    # === Rename ===
    if is_on_item and _is_visible("rename"):
        rename_action = menu.addAction("Rename")
        rename_action.setShortcut("F2")
        rename_action.triggered.connect(lambda: _rename(path, parent))

    # === Make Symbolic Link ===
    if is_on_item and _is_visible("make_symlink"):
        symlink_action = menu.addAction("Make Symbolic Link")
        symlink_action.triggered.connect(lambda: _make_symlink(path, current_dir, parent))

    # === Rotate Image (macOS Finder style) ===
    if is_on_item and is_file and _is_image_file(path):
        menu.addSeparator()
        rotate_left = menu.addAction(QIcon.fromTheme("object-rotate-left"), "Rotate Left")
        rotate_left.triggered.connect(lambda: _rotate_image(path, -90, parent))
        rotate_right = menu.addAction(QIcon.fromTheme("object-rotate-right"), "Rotate Right")
        rotate_right.triggered.connect(lambda: _rotate_image(path, 90, parent))

    # === Extract archive ===
    if is_on_item and is_file and _is_archive(path):
        menu.addSeparator()
        extract_here = menu.addAction(QIcon.fromTheme("archive-insert"), "Extract Here")
        extract_here.triggered.connect(lambda: _extract_here(path, parent))

        extract_to = menu.addAction(QIcon.fromTheme("folder-open"), "Extract To...")
        extract_to.triggered.connect(lambda: _extract_to(path, parent))

    # === Compress submenu ===
    if is_on_item:
        menu.addSeparator()
        compress_menu = menu.addMenu(QIcon.fromTheme("package-x-generic"), "Compress...")
        compress_zip = compress_menu.addAction("Compress to .zip")
        compress_zip.triggered.connect(lambda: _compress(path, ".zip", parent))

        compress_targz = compress_menu.addAction("Compress to .tar.gz")
        compress_targz.triggered.connect(lambda: _compress(path, ".tar.gz", parent))

    menu.addSeparator()

    # === Tags submenu ===
    if is_on_item:
        tags_menu = menu.addMenu("Tags")
        current_tag = get_tag(path)
        for tag_name, tag_hex in TAG_COLORS.items():
            tag_action = tags_menu.addAction(_make_tag_dot_icon(tag_hex), tag_name.capitalize())
            tag_action.setCheckable(True)
            tag_action.setChecked(current_tag == tag_name)
            # Capture variables for lambda
            tag_action.triggered.connect(
                lambda checked, t=tag_name, p=path: set_tag(p, t) if checked else remove_tag(p)
            )
        tags_menu.addSeparator()
        none_action = tags_menu.addAction("None")
        none_action.triggered.connect(lambda: remove_tag(path))

    menu.addSeparator()

    # === Move to Trash / Delete Permanently ===
    if is_on_item:
        if _is_visible("move_to_trash"):
            trash_action = menu.addAction(QIcon.fromTheme("user-trash"), "Move to Trash")
            trash_action.triggered.connect(lambda: _move_to_trash(path, parent))

        if _is_visible("delete_permanently"):
            delete_action = menu.addAction(QIcon.fromTheme("edit-delete"), "Delete Permanently")
            delete_action.triggered.connect(lambda: _delete_permanently(path, parent))

        menu.addSeparator()

    # === New Terminal Here ===
    if _is_visible("new_terminal_here"):
        terminal_action = menu.addAction(QIcon.fromTheme("utilities-terminal"), "New Terminal Here")
        terminal_action.triggered.connect(lambda: _open_terminal(current_dir))

    # === Launch as Administrator ===
    if is_on_item and _is_visible("launch_as_admin"):
        admin_action = menu.addAction(QIcon.fromTheme("dialog-password"), "Launch as Administrator")
        admin_action.triggered.connect(lambda: _launch_as_admin(path))

    # === Refresh ===
    if _is_visible("refresh"):
        refresh_action = menu.addAction(QIcon.fromTheme("view-refresh"), "Refresh")
        refresh_action.triggered.connect(lambda: _refresh(parent))

    menu.addSeparator()

    # === Properties ===
    if is_on_item and _is_visible("properties"):
        props_action = menu.addAction(QIcon.fromTheme("document-properties"), "Properties")
        props_action.triggered.connect(lambda: _show_properties(path, parent))

    return menu


# Image extensions for rotate detection
_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".tif", ".ico"}

# Archive suffixes handled by core.archive_ops
_ARCHIVE_EXTENSIONS = (".zip", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz", ".tar.zst", ".tzst", ".7z", ".tar")


def _is_image_file(path: str) -> bool:
    """Check if a file is a rotatable image (excludes SVG — vector, not raster)."""
    ext = os.path.splitext(path)[1].lower()
    return ext in _IMAGE_EXTENSIONS


def _is_archive(path: str) -> bool:
    """Check if a file is an extractable archive per core.archive_ops."""
    return path.lower().endswith(_ARCHIVE_EXTENSIONS)


def _make_tag_dot_icon(color_hex: str) -> QIcon:
    """Create a small colored dot icon for tag menu items."""
    from PyQt6.QtGui import QBrush, QColor, QPainter, QPixmap

    pixmap = QPixmap(12, 12)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QBrush(QColor(color_hex)))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(1, 1, 10, 10)
    painter.end()
    return QIcon(pixmap)


# === Action implementations ===


def _open_file(path: str):
    subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _open_with(path: str, parent):
    app_cmd, ok = QInputDialog.getText(parent, "Open With", "Application command:")
    if ok and app_cmd.strip():
        # Parse the command safely to prevent injection
        try:
            parts = shlex.split(app_cmd.strip())
        except ValueError:
            parts = [app_cmd.strip()]
        # Validate the executable exists on PATH or is an absolute path
        import shutil as _shutil

        exe = parts[0]
        if not (os.path.isfile(exe) and os.access(exe, os.X_OK)) and not _shutil.which(exe):
            QMessageBox.warning(parent, "Error", f"Command not found: {exe}")
            return
        subprocess.Popen(parts + [path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _open_dir(path: str, parent):
    """Navigate the parent file panel to this directory."""
    # Walk up to find the FilePanel and call navigate_to
    from widgets.file_panel import FilePanel

    widget = parent
    while widget:
        if isinstance(widget, FilePanel):
            widget.navigate_to(path)
            return
        widget = widget.parent() if hasattr(widget, "parent") else None


def _open_in_new_tab(path: str, parent):
    """Open directory in a new tab."""
    from widgets.file_panel import FilePanel

    widget = parent
    while widget:
        if isinstance(widget, FilePanel):
            widget.add_tab(path)
            return
        widget = widget.parent() if hasattr(widget, "parent") else None


def _move_to(path: str, parent):
    dest = get_existing_directory(parent, "Move to...", os.path.dirname(path))
    if dest:
        clipboard = FileClipboard.instance()
        clipboard.paste_requested.emit([path], dest, "cut")


def _copy_to(path: str, parent):
    dest = get_existing_directory(parent, "Copy to...", os.path.dirname(path))
    if dest:
        clipboard = FileClipboard.instance()
        clipboard.paste_requested.emit([path], dest, "copy")


def _new_file(directory: str, parent):
    name, ok = QInputDialog.getText(parent, "New File", "Filename:")
    if ok and name.strip():
        filepath = os.path.join(directory, name.strip())
        try:
            open(filepath, "w").close()
        except OSError as e:
            QMessageBox.warning(parent, "Error", f"Could not create file: {e}")


def _new_folder(directory: str, parent):
    name, ok = QInputDialog.getText(parent, "New Folder", "Folder name:")
    if ok and name.strip():
        dirpath = os.path.join(directory, name.strip())
        try:
            os.makedirs(dirpath, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(parent, "Error", f"Could not create folder: {e}")


def _rename(path: str, parent):
    old_name = os.path.basename(path)
    new_name, ok = QInputDialog.getText(parent, "Rename", "New name:", text=old_name)
    if ok and new_name.strip() and new_name.strip() != old_name:
        new_path = os.path.join(os.path.dirname(path), new_name.strip())
        try:
            os.rename(path, new_path)
        except OSError as e:
            QMessageBox.warning(parent, "Error", f"Could not rename: {e}")
            return
        undo_stack = _find_undo_stack(parent)
        if undo_stack is not None:
            undo_stack.record_rename(path, new_path)


def _make_symlink(path: str, current_dir: str, parent):
    link_name = os.path.basename(path) + " (link)"
    link_path = os.path.join(current_dir, link_name)
    try:
        os.symlink(path, link_path)
    except OSError as e:
        QMessageBox.warning(parent, "Error", f"Could not create symlink: {e}")


def _move_to_trash(path: str, parent):
    """Move file to the XDG trash via core.trash_undo (gio when available).

    Records the operation on the window's undo stack when one is exposed,
    so the deletion can be reverted with undo.
    """
    try:
        trashed = move_to_trash(path)
    except OSError as e:
        QMessageBox.warning(parent, "Error", f"Could not move to trash: {e}")
        return
    undo_stack = _find_undo_stack(parent)
    if undo_stack is not None and trashed is not None:
        undo_stack.record_trash(path, trashed)
    _refresh(parent)


def _find_undo_stack(parent):
    """Walk up the widget chain looking for an exposed undo_stack (UndoStack)."""
    widget = parent
    while widget:
        stack = getattr(widget, "undo_stack", None)
        if stack is not None and hasattr(stack, "record_trash"):
            return stack
        widget = widget.parent() if hasattr(widget, "parent") else None
    return None


def _delete_permanently(path: str, parent):
    reply = QMessageBox.question(
        parent,
        "Delete Permanently",
        f"Permanently delete '{os.path.basename(path)}'?\n\nThis cannot be undone.",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    if reply == QMessageBox.StandardButton.Yes:
        try:
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
        except OSError as e:
            QMessageBox.warning(parent, "Error", f"Could not delete: {e}")


def _extract_here(path: str, parent):
    """Extract an archive into the directory containing it."""
    _extract_archive(path, os.path.dirname(path), parent)


def _extract_to(path: str, parent):
    """Extract an archive into a user-chosen destination directory."""
    dest_dir = get_existing_directory(parent, "Extract To...", os.path.dirname(path))
    if dest_dir:
        _extract_archive(path, dest_dir, parent)


def _extract_archive(path: str, dest_dir: str, parent):
    """Run core.archive_ops.extract_archive with traversal/error reporting."""
    name = os.path.basename(path)
    try:
        extract_archive(path, dest_dir)
    except ArchiveTraversalError as e:
        QMessageBox.warning(
            parent,
            "Unsafe Archive",
            f"Refused to extract '{name}': an archive member tried to escape "
            f"the destination directory.\n\n{e}",
        )
        return
    except ArchiveError as e:
        QMessageBox.warning(parent, "Extraction Error", f"Could not extract '{name}':\n\n{e}")
        return
    except OSError as e:
        QMessageBox.warning(parent, "Extraction Error", f"Could not extract '{name}':\n\n{e}")
        return
    _refresh(parent)


def _compress(path: str, suffix: str, parent):
    """Create an archive of the selection via core.archive_ops.create_archive."""
    default_path = os.path.join(os.path.dirname(path), os.path.basename(path) + suffix)
    dest = get_save_file_name(parent, f"Compress to {suffix}", default_path, f"Archive (*{suffix})")
    if not dest:
        return
    if not dest.lower().endswith(suffix):
        dest += suffix
    try:
        create_archive([path], dest)
    except ArchiveError as e:
        QMessageBox.warning(parent, "Compression Error", f"Could not create archive:\n\n{e}")
        return
    except OSError as e:
        QMessageBox.warning(parent, "Compression Error", f"Could not create archive:\n\n{e}")
        return
    _refresh(parent)


def _open_terminal(directory: str):
    """Open terminal at directory. Uses preferred terminal from settings."""
    settings = Settings.instance()
    pref = settings.other.preferred_terminal

    terminal_commands = {
        "gnome-terminal": ["gnome-terminal", "--working-directory", directory],
        "xfce4-terminal": ["xfce4-terminal", "--working-directory", directory],
        "konsole": ["konsole", "--workdir", directory],
        "alacritty": ["alacritty", "--working-directory", directory],
        "kitty": ["kitty", "--directory", directory],
        "xterm": ["xterm", "-e", f"cd {shlex.quote(directory)} && bash"],
    }

    if pref != "auto" and pref in terminal_commands:
        try:
            subprocess.Popen(terminal_commands[pref], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except FileNotFoundError:
            pass  # Fall through to auto-detect

    # Auto-detect
    for cmd in terminal_commands.values():
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except FileNotFoundError:
            continue


def _launch_as_admin(path: str):
    """Open file/folder with elevated privileges via pkexec."""
    try:
        subprocess.Popen(["pkexec", "xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        pass


def _refresh(parent):
    """Trigger refresh on the parent file panel."""
    from widgets.file_panel import FilePanel

    widget = parent
    while widget:
        if isinstance(widget, FilePanel):
            widget.refresh_view()
            return
        widget = widget.parent() if hasattr(widget, "parent") else None


def _show_properties(path: str, parent):
    """Show file properties dialog."""
    try:
        stat = os.stat(path)
        name = os.path.basename(path)
        is_dir = os.path.isdir(path)

        info_lines = [
            f"Name: {name}",
            f"Path: {path}",
            f"Type: {'Directory' if is_dir else 'File'}",
            f"Size: {_format_size(stat.st_size)}",
            f"Permissions: {oct(stat.st_mode)[-3:]}",
            f"Owner UID: {stat.st_uid}",
            f"Group GID: {stat.st_gid}",
        ]

        from datetime import datetime

        info_lines.append(f"Modified: {datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S')}")
        info_lines.append(f"Created: {datetime.fromtimestamp(stat.st_ctime).strftime('%Y-%m-%d %H:%M:%S')}")
        info_lines.append(f"Accessed: {datetime.fromtimestamp(stat.st_atime).strftime('%Y-%m-%d %H:%M:%S')}")

        if is_dir:
            try:
                item_count = len(os.listdir(path))
                info_lines.append(f"Contents: {item_count} items")
            except PermissionError:
                info_lines.append("Contents: (permission denied)")

        QMessageBox.information(parent, f"Properties — {name}", "\n".join(info_lines))
    except OSError as e:
        QMessageBox.warning(parent, "Error", f"Could not read properties: {e}")


def _rotate_image(path: str, degrees: int, parent):
    """Rotate an image file in-place. degrees: -90 = left, 90 = right.

    Uses PIL/Pillow. Preserves EXIF data. Modifies the file on disk,
    same behavior as macOS Finder's Rotate Left/Right.
    """
    try:
        from PIL import Image

        img = Image.open(path)

        # PIL rotate is counter-clockwise, so:
        # "Rotate Left" (-90) = 90 degrees CCW in PIL
        # "Rotate Right" (90) = 270 degrees CCW in PIL
        if degrees == -90:
            rotated = img.transpose(Image.Transpose.ROTATE_90)
        elif degrees == 90:
            rotated = img.transpose(Image.Transpose.ROTATE_270)
        else:
            rotated = img.rotate(-degrees, expand=True)

        # Preserve format
        fmt = img.format or "PNG"
        save_kwargs = {}
        if fmt.upper() == "JPEG":
            save_kwargs["quality"] = 95
            save_kwargs["exif"] = img.info.get("exif", b"")
        elif fmt.upper() == "PNG":
            save_kwargs["optimize"] = True

        rotated.save(path, format=fmt, **save_kwargs)

        # Refresh the parent file panel view
        _refresh(parent)
    except ImportError:
        QMessageBox.warning(
            parent, "Error", "Pillow (PIL) is required for image rotation.\nInstall with: pip install Pillow"
        )
    except Exception as e:
        QMessageBox.warning(parent, "Error", f"Could not rotate image: {e}")


def _format_size(size_bytes: int) -> str:
    from utils import format_size

    return format_size(size_bytes)
