"""Archive list / extract / create with strict path-traversal protection.

Supported formats:
- ``.zip``                        — stdlib zipfile
- ``.tar``, ``.tar.gz``/``.tgz``  — stdlib tarfile
- ``.tar.bz2``/``.tbz2``, ``.tar.xz``/``.txz``
- ``.tar.zst``/``.tzst``          — tarfile + the ``zstandard`` module, when installed
- ``.7z``                         — the 7z CLI, when installed

Security: every member name is validated against the destination before anything
is extracted. Absolute paths, ``..`` components, drive-letter paths, symlink or
hardlink targets that resolve outside the destination, and special device
members are rejected with :class:`ArchiveTraversalError`. Tar extraction runs
through the ``"data"`` filter on Python 3.12+ as a second line of defense.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from datetime import datetime

#: 7z CLI calls must finish within this many seconds.
SEVENZIP_TIMEOUT_S = 60

_TAR_SUFFIXES = {
    ".tar": "w",
    ".tar.gz": "w:gz",
    ".tgz": "w:gz",
    ".tar.bz2": "w:bz2",
    ".tbz2": "w:bz2",
    ".tar.xz": "w:xz",
    ".txz": "w:xz",
}
_KNOWN_SUFFIXES = (".tar.zst", ".tzst", ".7z", ".zip", *_TAR_SUFFIXES)


class ArchiveError(Exception):
    """Generic archive failure (bad file, CLI error, ...)."""


class UnsupportedArchiveError(ArchiveError):
    """Format not supported, or its backend (zstandard / 7z) is missing."""


class ArchiveTraversalError(ArchiveError):
    """A member tried to escape the destination directory."""


def archive_format(path: str) -> str | None:
    """Classify *path* by suffix: "zip", "tar", "tar_zst", "7z", or None."""
    lower = path.lower()
    for suffix in _KNOWN_SUFFIXES:
        if lower.endswith(suffix):
            if suffix == ".zip":
                return "zip"
            if suffix == ".7z":
                return "7z"
            if suffix in (".tar.zst", ".tzst"):
                return "tar_zst"
            return "tar"
    return None


def _7z_binary() -> str | None:
    return shutil.which("7z") or shutil.which("7zz") or shutil.which("7za")


def _zstd_module():
    try:
        import zstandard  # noqa: PLC0415 - optional dependency, import lazily
    except ImportError:
        return None
    return zstandard


# ------------------------------------------------------------------ listing


def list_archive(path: str) -> list[dict]:
    """List members as dicts: name, size, is_dir, mtime (epoch or None)."""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    fmt = archive_format(path)
    if fmt is None:
        raise UnsupportedArchiveError(f"unsupported archive format: {path}")
    if fmt == "zip":
        return _list_zip(path)
    if fmt == "7z":
        return _list_7z(path)
    if fmt == "tar_zst":
        with _open_zst_tar(path) as tf:
            return _tar_members(tf)
    return _list_tar(path)


def _list_zip(path: str) -> list[dict]:
    try:
        with zipfile.ZipFile(path) as zf:
            members = []
            for info in zf.infolist():
                mtime = None
                if info.date_time and info.date_time[0] >= 1980:
                    with contextlib.suppress(ValueError, OverflowError):
                        mtime = datetime(*info.date_time).timestamp()
                members.append(
                    {
                        "name": _normalize_member_name(info.filename),
                        "size": info.file_size,
                        "is_dir": info.is_dir(),
                        "mtime": mtime,
                    }
                )
            return members
    except zipfile.BadZipFile as exc:
        raise ArchiveError(f"{os.path.basename(path)} is not a valid zip archive: {exc}") from exc


def _list_tar(path: str) -> list[dict]:
    try:
        with tarfile.open(path, "r:*") as tf:
            return _tar_members(tf)
    except tarfile.TarError as exc:
        raise ArchiveError(f"{os.path.basename(path)} is not a valid tar archive: {exc}") from exc


def _tar_members(tf: tarfile.TarFile) -> list[dict]:
    return [
        {
            "name": _normalize_member_name(member.name),
            "size": member.size,
            "is_dir": member.isdir(),
            "mtime": member.mtime or None,
        }
        for member in tf
    ]


def _list_7z(path: str) -> list[dict]:
    binary = _7z_binary()
    if binary is None:
        raise UnsupportedArchiveError("the 7z CLI is not installed")
    proc = subprocess.run(
        [binary, "l", "-ba", "-slt", path],
        capture_output=True,
        text=True,
        timeout=SEVENZIP_TIMEOUT_S,
    )
    if proc.returncode != 0:
        raise ArchiveError(proc.stderr.strip() or f"7z exited with status {proc.returncode}")
    members: list[dict] = []
    block: dict[str, str] = {}

    def flush():
        nonlocal block
        if block and "Path" in block and "Attributes" in block:  # skip archive summary block
            attributes = block.get("Attributes", "")
            size_text = block.get("Size", "0")
            mtime = None
            modified = block.get("Modified", "")
            with contextlib.suppress(ValueError):
                mtime = datetime.strptime(modified, "%Y-%m-%d %H:%M:%S").timestamp()
            members.append(
                {
                    "name": _normalize_member_name(block["Path"]),
                    "size": int(size_text) if size_text.isdigit() else 0,
                    "is_dir": "D" in attributes.split(),
                    "mtime": mtime,
                }
            )
        block = {}

    for line in proc.stdout.splitlines():
        if not line.strip():
            flush()
            continue
        if " = " in line:
            key, _, value = line.partition(" = ")
            block[key.strip()] = value.strip()
    flush()
    return members


# ---------------------------------------------------------------- extraction


def extract_archive(path: str, dest_dir: str) -> None:
    """Extract *path* into *dest_dir*, refusing any member that escapes it."""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    dest_root = os.path.realpath(os.path.abspath(dest_dir))
    os.makedirs(dest_root, exist_ok=True)
    fmt = archive_format(path)
    if fmt is None:
        raise UnsupportedArchiveError(f"unsupported archive format: {path}")
    if fmt == "zip":
        _extract_zip(path, dest_root)
    elif fmt == "7z":
        _extract_7z(path, dest_root)
    elif fmt == "tar_zst":
        with _open_zst_tar(path) as tf:
            _extract_tar_members(tf, dest_root)
    else:
        _extract_tar_file(path, dest_root)


def _extract_zip(path: str, dest_root: str) -> None:
    try:
        with zipfile.ZipFile(path) as zf:
            plan = []
            for info in zf.infolist():
                target = _safe_target(dest_root, info.filename)
                if target is not None:
                    plan.append((info, target))
            for info, target in plan:
                if info.is_dir():
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                try:
                    with zf.open(info) as srcfh, open(target, "wb") as outfh:
                        shutil.copyfileobj(srcfh, outfh)
                except RuntimeError as exc:  # encrypted entries / unknown compression
                    raise ArchiveError(f"{os.path.basename(path)}: {exc}") from exc
    except zipfile.BadZipFile as exc:
        raise ArchiveError(f"{os.path.basename(path)} is not a valid zip archive: {exc}") from exc


def _extract_tar_file(path: str, dest_root: str) -> None:
    try:
        with tarfile.open(path, "r:*") as tf:
            _extract_tar_members(tf, dest_root)
    except tarfile.TarError as exc:
        raise ArchiveError(f"{os.path.basename(path)} is not a valid tar archive: {exc}") from exc


def _extract_tar_members(tf: tarfile.TarFile, dest_root: str) -> None:
    safe_members = []
    for member in tf:
        target = _safe_target(dest_root, member.name)
        if target is None:
            continue
        if member.issym() or member.islnk():
            link_target = os.path.realpath(os.path.join(os.path.dirname(target), member.linkname))
            if not _within(dest_root, link_target):
                raise ArchiveTraversalError(
                    f"member {member.name!r} links outside the destination: {member.linkname!r}"
                )
        elif not (member.isreg() or member.isdir()):
            raise ArchiveTraversalError(f"refusing special archive member: {member.name!r}")
        safe_members.append(member)
    kwargs: dict = {"members": safe_members}
    if sys.version_info >= (3, 12):
        kwargs["filter"] = "data"  # second line of defense on modern Python
    tf.extractall(path=dest_root, **kwargs)


def _extract_7z(path: str, dest_root: str) -> None:
    # Validate every member path first, then hand over to the CLI.
    for member in _list_7z(path):
        _safe_target(dest_root, member["name"])
    binary = _7z_binary()
    if binary is None:  # raced away between listing and extraction
        raise UnsupportedArchiveError("the 7z CLI is not installed")
    proc = subprocess.run(
        [binary, "x", "-y", f"-o{dest_root}", path],
        capture_output=True,
        text=True,
        timeout=SEVENZIP_TIMEOUT_S,
    )
    if proc.returncode != 0:
        raise ArchiveError(proc.stderr.strip() or f"7z exited with status {proc.returncode}")


@contextlib.contextmanager
def _open_zst_tar(path: str):
    """Open a .tar.zst by spooling the decompressed tar to a temp file."""
    zstandard = _zstd_module()
    if zstandard is None:
        raise UnsupportedArchiveError(".tar.zst support requires the 'zstandard' module")
    dctx = zstandard.ZstdDecompressor()
    with open(path, "rb") as source, tempfile.TemporaryFile() as spool:
        dctx.copy_stream(source, spool)
        spool.seek(0)
        with tarfile.open(fileobj=spool, mode="r:") as tf:
            yield tf


# -------------------------------------------------------------- validation


def _normalize_member_name(name: str) -> str:
    """Strip archive-style './' prefixes and trailing slashes."""
    name = name.replace("\\", "/")
    while name.startswith("./"):
        name = name[2:]
    return name.rstrip("/")


def _within(root: str, path: str) -> bool:
    return path == root or path.startswith(root + os.sep)


def _safe_target(dest_root: str, member_name: str) -> str | None:
    """Resolve a member name to a target path inside dest_root.

    Returns None for root placeholders ("." entries). Raises
    ArchiveTraversalError for anything that would escape dest_root.
    """
    name = _normalize_member_name(member_name)
    parts = [part for part in name.split("/") if part not in ("", ".")]
    if not parts:
        return None
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise ArchiveTraversalError(f"absolute member path rejected: {member_name!r}")
    if ".." in parts:
        raise ArchiveTraversalError(f"member escapes the destination: {member_name!r}")
    target = os.path.realpath(os.path.join(dest_root, *parts))
    if not _within(dest_root, target):
        raise ArchiveTraversalError(f"member escapes the destination: {member_name!r}")
    return target


# ---------------------------------------------------------------- creation


def create_archive(sources: list[str], dest_path: str) -> str:
    """Create *dest_path* from *sources* (files and/or directories).

    Directory sources are added recursively; arcnames are relative to the
    sources' common parent so multi-source archives stay flat and sane.
    Returns the archive path. Raises UnsupportedArchiveError for unknown
    suffixes or missing optional backends.
    """
    if not sources:
        raise ValueError("no sources given")
    sources = [os.path.abspath(s) for s in sources]
    for source in sources:
        if not os.path.exists(source):
            raise FileNotFoundError(source)
    dest_path = os.path.abspath(dest_path)
    fmt = archive_format(dest_path)
    if fmt is None:
        raise UnsupportedArchiveError(f"unsupported archive format: {dest_path}")
    os.makedirs(os.path.dirname(dest_path) or ".", exist_ok=True)
    arcnames = _arcname_map(sources)
    if fmt == "zip":
        _create_zip(sources, arcnames, dest_path)
    elif fmt == "7z":
        _create_7z(sources, dest_path)
    elif fmt == "tar_zst":
        _create_zst_tar(sources, arcnames, dest_path)
    else:
        _create_tar(sources, arcnames, dest_path)
    return dest_path


def _arcname_map(sources: list[str]) -> dict[str, str]:
    if len(sources) == 1:
        name = os.path.basename(sources[0].rstrip(os.sep))
        return {sources[0]: name or sources[0].replace(os.sep, "_")}
    base = os.path.commonpath([os.path.dirname(s) for s in sources])
    mapping = {}
    for source in sources:
        rel = os.path.relpath(source, base)
        if rel.startswith(".."):  # different mount points: fall back to basename
            rel = os.path.basename(source)
        mapping[source] = rel.replace(os.sep, "/")
    return mapping


def _dir_info(arcname: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(arcname if arcname.endswith("/") else arcname + "/")
    info.external_attr = (0o755 & 0xFFFF) << 16 | 0x10  # MS-DOS directory flag
    return info


def _create_zip(sources: list[str], arcnames: dict[str, str], dest_path: str) -> None:
    with zipfile.ZipFile(dest_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for source in sources:
            arc = arcnames[source]
            if not os.path.isdir(source):
                zf.write(source, arc)
                continue
            zf.writestr(_dir_info(arc), b"")
            for dirpath, dirs, files in os.walk(source):
                dirs.sort()
                rel = os.path.relpath(dirpath, source)
                prefix = arc if rel == "." else f"{arc}/{rel.replace(os.sep, '/')}"
                for name in dirs:
                    zf.writestr(_dir_info(f"{prefix}/{name}"), b"")
                for name in sorted(files):
                    zf.write(os.path.join(dirpath, name), f"{prefix}/{name}")


def _create_tar(sources: list[str], arcnames: dict[str, str], dest_path: str) -> None:
    suffix = next(s for s in _TAR_SUFFIXES if dest_path.lower().endswith(s))
    with tarfile.open(dest_path, _TAR_SUFFIXES[suffix]) as tf:
        for source in sources:
            tf.add(source, arcname=arcnames[source], recursive=True)


def _create_zst_tar(sources: list[str], arcnames: dict[str, str], dest_path: str) -> None:
    zstandard = _zstd_module()
    if zstandard is None:
        raise UnsupportedArchiveError(".tar.zst support requires the 'zstandard' module")
    cctx = zstandard.ZstdCompressor()
    with open(dest_path, "wb") as raw, cctx.stream_writer(raw) as compressed:
        with tarfile.open(fileobj=compressed, mode="w") as tf:
            for source in sources:
                tf.add(source, arcname=arcnames[source], recursive=True)


def _create_7z(sources: list[str], dest_path: str) -> None:
    binary = _7z_binary()
    if binary is None:
        raise UnsupportedArchiveError("the 7z CLI is not installed")
    proc = subprocess.run(
        [binary, "a", "-y", dest_path, *sources],
        capture_output=True,
        text=True,
        timeout=SEVENZIP_TIMEOUT_S,
    )
    if proc.returncode != 0:
        raise ArchiveError(proc.stderr.strip() or f"7z exited with status {proc.returncode}")
