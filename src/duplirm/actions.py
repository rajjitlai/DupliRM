"""Reporting and safe file actions (dry-run, quarantine, delete)."""

from __future__ import annotations

import ctypes
import shutil
import sys
from collections.abc import Iterable
from pathlib import Path

from duplirm.matcher import ScanResult

_FO_DELETE = 3
_FOF_SILENT = 0x0004
_FOF_NOCONFIRMATION = 0x0010
_FOF_ALLOWUNDO = 0x0040
_FOF_NOERRORUI = 0x0400


def format_bytes(num_bytes: int) -> str:
    """Format a byte count into a human-readable string."""
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            return f"{int(size)} B" if unit == "B" else f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{num_bytes} B"


def _unique_destination(dest_dir: Path, source: Path) -> Path:
    candidate = dest_dir / source.name
    if not candidate.exists():
        return candidate
    counter = 1
    while True:
        candidate = dest_dir / f"{source.stem} ({counter}){source.suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def format_report(result: ScanResult, dry_run: bool = True) -> str:
    """Render a readable CLI summary of duplicate groups and warnings."""
    lines: list[str] = []
    mode = "DRY-RUN" if dry_run else "APPLY"
    total_dups = sum(len(g.duplicates) for g in result.groups)
    reclaimable = sum(g.size * len(g.duplicates) for g in result.groups)

    lines.append(
        f"[{mode}] Found {len(result.groups)} duplicate group(s), "
        f"{total_dups} redundant file(s) ({format_bytes(reclaimable)} reclaimable)."
    )
    for index, group in enumerate(result.groups, start=1):
        lines.append(f"\nGroup {index} ({format_bytes(group.size)} each):")
        lines.append(f"  KEEP: {group.keep}")
        for dup in group.duplicates:
            lines.append(f"  DUP:  {dup}")

    if result.conflicts:
        lines.append(
            f"\nWarnings: {len(result.conflicts)} copy-named file(s) differ "
            "from base file (skipped for safety):"
        )
        for conflict in result.conflicts:
            lines.append(f"  DIFF: {conflict.copy_file} != {conflict.base_file}")

    if result.errors:
        lines.append(f"\nErrors: {len(result.errors)} file(s) could not be read.")
        for path, message in result.errors:
            lines.append(f"  ERR:  {path} ({message})")

    return "\n".join(lines)


def _windows_recycle(path: Path) -> None:
    from ctypes import wintypes

    class _SHFileOpStructW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", ctypes.c_ushort),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", wintypes.LPVOID),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    flags = _FOF_ALLOWUNDO | _FOF_NOCONFIRMATION | _FOF_SILENT | _FOF_NOERRORUI
    op = _SHFileOpStructW(
        hwnd=None,
        wFunc=_FO_DELETE,
        pFrom=f"{path.resolve()}\0\0",
        pTo=None,
        fFlags=flags,
    )
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if code != 0 or op.fAnyOperationsAborted:
        raise OSError(f"Recycle Bin move failed for {path} (code {code}).")


def send_to_recycle_bin(path: Path) -> None:
    """Move a single file to the OS Recycle Bin / Trash."""
    try:
        from send2trash import send2trash
    except ImportError:
        if sys.platform == "win32":
            _windows_recycle(path)
            return
        raise RuntimeError(
            "Install 'send2trash' or use --quarantine on non-Windows platforms."
        ) from None
    send2trash(str(path))


def recycle_paths(paths: Iterable[Path]) -> list[Path]:
    """Move selected files to the OS Recycle Bin."""
    recycled: list[Path] = []
    for path in paths:
        send_to_recycle_bin(path)
        recycled.append(path)
    return recycled


def quarantine_paths(paths: Iterable[Path], dest_dir: Path) -> list[tuple[Path, Path]]:
    """Move selected files into ``dest_dir`` using unique filenames."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    moved: list[tuple[Path, Path]] = []
    for src in paths:
        target = _unique_destination(dest_dir, src)
        shutil.move(str(src), str(target))
        moved.append((src, target))
    return moved


def delete_paths(paths: Iterable[Path]) -> list[Path]:
    """Permanently delete selected files."""
    deleted: list[Path] = []
    for path in paths:
        path.unlink()
        deleted.append(path)
    return deleted


def quarantine_duplicates(result: ScanResult, dest_dir: Path) -> list[tuple[Path, Path]]:
    """Move all confirmed duplicate files into ``dest_dir`` safely."""
    return quarantine_paths(
        (dup for group in result.groups for dup in group.duplicates),
        dest_dir,
    )


def delete_duplicates(result: ScanResult) -> list[Path]:
    """Permanently delete all confirmed duplicate files."""
    return delete_paths(dup for group in result.groups for dup in group.duplicates)


def recycle_duplicates(result: ScanResult) -> list[Path]:
    """Move all confirmed duplicate files to the OS Recycle Bin."""
    return recycle_paths(dup for group in result.groups for dup in group.duplicates)
