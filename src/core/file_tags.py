"""File tagging via Linux extended file attributes (xattr).

Uses the user.ultrafinder.tag namespace to persist color tags directly on files.
Supported on ext4, btrfs, xfs, ZFS, tmpfs. Gracefully fails on FAT/NTFS/CIFS.
Zero external dependencies — uses Python stdlib os.setxattr/getxattr (Python 3.3+).
"""

import os
from typing import Optional

XATTR_KEY = "user.ultrafinder.tag"

# Canonical tag colors — same as sidebar
TAG_COLORS = {
    "red": "#FF3B30",
    "orange": "#FF9500",
    "yellow": "#FFCC00",
    "green": "#34C759",
    "blue": "#007AFF",
    "purple": "#AF52DE",
    "gray": "#8E8E93",
}


def get_tag(path: str) -> Optional[str]:
    """Read the color tag from a file's extended attributes.

    Returns the tag name (e.g. 'red') or None if untagged or unsupported.
    """
    try:
        value = os.getxattr(path, XATTR_KEY)
        tag = value.decode("utf-8", errors="replace").strip()
        return tag if tag in TAG_COLORS else None
    except OSError:
        return None


def set_tag(path: str, tag: str) -> bool:
    """Set a color tag on a file via extended attributes.

    Args:
        path: File or directory path.
        tag: Tag name (must be one of TAG_COLORS keys).

    Returns True on success, False if filesystem doesn't support xattr.
    """
    if tag not in TAG_COLORS:
        return False
    try:
        os.setxattr(path, XATTR_KEY, tag.encode("utf-8"))
        return True
    except OSError:
        return False


def remove_tag(path: str) -> bool:
    """Remove the color tag from a file.

    Returns True on success, False if no tag exists or unsupported.
    """
    try:
        os.removexattr(path, XATTR_KEY)
        return True
    except OSError:
        return False


def get_tag_color(tag: str) -> Optional[str]:
    """Get the hex color string for a tag name."""
    return TAG_COLORS.get(tag)


def get_tagged_files(directory: str, tag: str) -> list[str]:
    """Scan a directory (non-recursive) for files with the given tag.

    Returns list of full paths that have the matching tag.
    """
    results: list[str] = []
    if tag not in TAG_COLORS:
        return results
    try:
        for entry in os.scandir(directory):
            try:
                val = os.getxattr(entry.path, XATTR_KEY)
                if val.decode("utf-8", errors="replace").strip() == tag:
                    results.append(entry.path)
            except OSError:
                continue
    except OSError:
        pass
    return results


def get_all_tagged_files(directory: str) -> dict[str, str]:
    """Scan a directory and return {path: tag_name} for all tagged files."""
    results = {}
    try:
        for entry in os.scandir(directory):
            try:
                val = os.getxattr(entry.path, XATTR_KEY)
                tag = val.decode("utf-8", errors="replace").strip()
                if tag in TAG_COLORS:
                    results[entry.path] = tag
            except OSError:
                continue
    except OSError:
        pass
    return results
