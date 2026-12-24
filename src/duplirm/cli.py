"""Command-line interface for DupliRM."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from duplirm import __version__
from duplirm.actions import (
    delete_duplicates,
    format_report,
    quarantine_duplicates,
    recycle_duplicates,
)
from duplirm.matcher import ScanResult, find_duplicates
from duplirm.perceptual import find_similar_images, is_pillow_available
from duplirm.scanner import scan_sources


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the ``duplirm`` CLI."""
    parser = argparse.ArgumentParser(
        prog="duplirm",
        description=(
            "Find duplicate files across dynamic source folders using multi-stage "
            "content hashing and copy-suffix filename heuristics."
        ),
    )
    parser.add_argument(
        "sources",
        nargs="*",
        type=Path,
        default=[Path(".")],
        help="One or more folders/files to scan (defaults to current directory).",
    )
    parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="Only scan top-level files in each source folder.",
    )
    parser.add_argument(
        "--ext",
        nargs="+",
        metavar="EXT",
        help="Restrict scan to specific extensions (e.g. --ext .jpg .png .mp4).",
    )
    parser.add_argument(
        "--exclude",
        nargs="+",
        metavar="DIR",
        help="Additional directory names to skip during recursive scans.",
    )
    action_group = parser.add_mutually_exclusive_group()
    action_group.add_argument(
        "--recycle",
        action="store_true",
        help="Move confirmed duplicates to the OS Recycle Bin.",
    )
    action_group.add_argument(
        "--quarantine",
        type=Path,
        metavar="DIR",
        help="Move confirmed duplicates into DIR instead of deleting.",
    )
    action_group.add_argument(
        "--delete",
        action="store_true",
        help="Permanently delete confirmed duplicates (asks for confirmation).",
    )
    parser.add_argument(
        "--similar",
        action="store_true",
        help="Also detect visually similar images using perceptual dHash (needs Pillow).",
    )
    parser.add_argument(
        "--threshold",
        type=int,
        default=6,
        help="Max Hamming distance for --similar image matching (default: 6).",
    )
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Skip interactive confirmation prompt for --delete.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _confirm_delete(result: ScanResult) -> bool:
    count = sum(len(g.duplicates) for g in result.groups)
    answer = input(f"Permanently delete {count} duplicate file(s)? [y/N]: ")
    return answer.strip().lower() in {"y", "yes"}


def _apply_action(args: argparse.Namespace, result: ScanResult) -> int:
    if not result.groups:
        return 0
    if args.recycle:
        recycled = recycle_duplicates(result)
        print(f"\nMoved {len(recycled)} duplicate file(s) to Recycle Bin.")
        return 0
    if args.quarantine is not None:
        moved = quarantine_duplicates(result, args.quarantine.resolve())
        print(f"\nMoved {len(moved)} duplicate file(s) to {args.quarantine}.")
        return 0
    if args.delete:
        if args.yes or _confirm_delete(result):
            deleted = delete_duplicates(result)
            print(f"\nDeleted {len(deleted)} duplicate file(s).")
        else:
            print("\nAborted. No files were deleted.")
    return 0


def _print_similar_report(files: list[Path], result: ScanResult, threshold: int) -> None:
    if not is_pillow_available():
        print("\nNote: Install Pillow ('pip install -e .[media]') for --similar.")
        return
    exact_dups = {dup for group in result.groups for dup in group.duplicates}
    similar, errors = find_similar_images(files, exclude=exact_dups, threshold=threshold)
    print(f"\nSimilar image groups (dHash <= {threshold}): {len(similar)}")
    for index, group in enumerate(similar, start=1):
        print(f"  Similar {index} (max distance {group.max_distance}):")
        print(f"    KEEP:    {group.keep}")
        for dup in group.duplicates:
            print(f"    SIMILAR: {dup}")
    for path, message in errors:
        print(f"    ERR:     {path} ({message})")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the DupliRM CLI and return an exit status code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        files = scan_sources(
            sources=args.sources,
            recursive=not args.no_recursive,
            extensions=args.ext,
            excludes=args.exclude,
        )
    except FileNotFoundError as exc:
        print(f"Error: {exc}")
        return 1

    result = find_duplicates(files)
    is_dry_run = not args.recycle and args.quarantine is None and not args.delete
    print(format_report(result, dry_run=is_dry_run))
    if args.similar:
        _print_similar_report(files, result, args.threshold)
    return _apply_action(args, result)
