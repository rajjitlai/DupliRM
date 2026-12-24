"""Tkinter desktop UI for DupliRM."""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from duplirm import __version__
from duplirm.actions import (
    delete_paths,
    format_bytes,
    quarantine_paths,
    recycle_paths,
)
from duplirm.matcher import ScanResult, find_duplicates
from duplirm.perceptual import (
    SimilarImageGroup,
    find_similar_images,
    is_pillow_available,
)
from duplirm.scanner import scan_sources


class DupliRMApp:
    """Main desktop window for scanning and managing duplicate files."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"DupliRM v{__version__} — Duplicate File Finder")
        self.root.geometry("940x640")
        self.root.minsize(760, 500)

        self.sources: list[Path] = []
        self.exact_paths: dict[str, Path] = {}
        self.similar_paths: dict[str, Path] = {}
        self.recursive_var = tk.BooleanVar(value=True)
        self.perceptual_var = tk.BooleanVar(value=is_pillow_available())
        self.threshold_var = tk.IntVar(value=6)
        self.ext_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="Add one or more folders to begin.")

        self._build_ui()

    def _build_ui(self) -> None:
        container = ttk.Frame(self.root, padding=12)
        container.pack(fill=tk.BOTH, expand=True)
        self._build_sources_panel(container)
        self._build_options_bar(container)
        self._build_tabs(container)
        self._build_action_bar(container)
        status = ttk.Label(container, textvariable=self.status_var, anchor=tk.W)
        status.pack(fill=tk.X, pady=(6, 0))

    def _build_sources_panel(self, parent: ttk.Frame) -> None:
        frame = ttk.LabelFrame(parent, text="Source Folders", padding=8)
        frame.pack(fill=tk.X)

        self.source_list = tk.Listbox(frame, height=4, selectmode=tk.EXTENDED)
        self.source_list.pack(side=tk.LEFT, fill=tk.X, expand=True)

        btns = ttk.Frame(frame)
        btns.pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(btns, text="Add Folder", command=self._add_folder).pack(
            fill=tk.X, pady=2
        )
        ttk.Button(btns, text="Remove", command=self._remove_selected_sources).pack(
            fill=tk.X, pady=2
        )
        ttk.Button(btns, text="Clear", command=self._clear_sources).pack(
            fill=tk.X, pady=2
        )

    def _build_options_bar(self, parent: ttk.Frame) -> None:
        bar = ttk.Frame(parent, padding=(0, 8))
        bar.pack(fill=tk.X)
        ttk.Checkbutton(
            bar, text="Recursive scan", variable=self.recursive_var
        ).pack(side=tk.LEFT)

        pillow_ok = is_pillow_available()
        chk = ttk.Checkbutton(
            bar,
            text="Similar images (dHash)",
            variable=self.perceptual_var,
            state=tk.NORMAL if pillow_ok else tk.DISABLED,
        )
        chk.pack(side=tk.LEFT, padx=(12, 4))
        ttk.Label(bar, text="Threshold:").pack(side=tk.LEFT)
        ttk.Spinbox(
            bar, from_=1, to=16, width=4, textvariable=self.threshold_var
        ).pack(side=tk.LEFT, padx=(4, 12))

        ttk.Label(bar, text="Extensions:").pack(side=tk.LEFT)
        ttk.Entry(bar, textvariable=self.ext_var, width=18).pack(
            side=tk.LEFT, padx=(4, 12)
        )
        self.scan_btn = ttk.Button(bar, text="Scan Now", command=self._start_scan)
        self.scan_btn.pack(side=tk.RIGHT)

    def _build_tabs(self, parent: ttk.Frame) -> None:
        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self.exact_tree = self._make_tree(
            self.notebook, "Exact Duplicates", ("role", "size", "path")
        )
        self.similar_tree = self._make_tree(
            self.notebook, "Similar Images", ("role", "distance", "path")
        )
        self.conflict_tree = self._make_tree(
            self.notebook, "Name Conflicts", ("base", "copy")
        )

    def _make_tree(
        self,
        notebook: ttk.Notebook,
        title: str,
        columns: tuple[str, ...],
    ) -> ttk.Treeview:
        frame = ttk.Frame(notebook, padding=4)
        notebook.add(frame, text=title)
        tree = ttk.Treeview(
            frame, columns=columns, show="headings", selectmode=tk.EXTENDED
        )
        for col in columns:
            tree.heading(col, text=col.capitalize())
            width = 480 if col in {"path", "base", "copy"} else 100
            tree.column(col, width=width, anchor=tk.W)
        scroll = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        return tree

    def _build_action_bar(self, parent: ttk.Frame) -> None:
        bar = ttk.Frame(parent, padding=(0, 8, 0, 0))
        bar.pack(fill=tk.X)
        ttk.Button(
            bar, text="Select All Duplicates", command=self._select_all_duplicates
        ).pack(side=tk.LEFT)
        ttk.Button(
            bar, text="Move to Recycle Bin", command=self._action_recycle
        ).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(
            bar, text="Move to Quarantine", command=self._action_quarantine
        ).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(
            bar, text="Delete Permanently", command=self._action_delete
        ).pack(side=tk.RIGHT)

    def _add_folder(self) -> None:
        folder = filedialog.askdirectory(title="Select folder to scan")
        if not folder:
            return
        path = Path(folder).resolve()
        if path not in self.sources:
            self.sources.append(path)
            self.source_list.insert(tk.END, str(path))

    def _remove_selected_sources(self) -> None:
        for index in reversed(self.source_list.curselection()):
            self.source_list.delete(index)
            del self.sources[index]

    def _clear_sources(self) -> None:
        self.source_list.delete(0, tk.END)
        self.sources.clear()

    def _parse_extensions(self) -> list[str] | None:
        raw = self.ext_var.get().replace(",", " ").split()
        return raw or None

    def _start_scan(self) -> None:
        if not self.sources:
            messagebox.showinfo("DupliRM", "Add at least one folder first.")
            return
        self.scan_btn.configure(state=tk.DISABLED)
        self.status_var.set("Scanning files...")
        args = (
            list(self.sources),
            self.recursive_var.get(),
            self._parse_extensions(),
            self.perceptual_var.get(),
            self.threshold_var.get(),
        )
        threading.Thread(target=self._run_scan, args=args, daemon=True).start()

    def _run_scan(
        self,
        sources: list[Path],
        recursive: bool,
        extensions: list[str] | None,
        use_perceptual: bool,
        threshold: int,
    ) -> None:
        try:
            files = scan_sources(sources, recursive=recursive, extensions=extensions)
            result = find_duplicates(files)
            exact_dups = {d for g in result.groups for d in g.duplicates}
            similar: tuple[SimilarImageGroup, ...] = ()
            if use_perceptual:
                similar, _ = find_similar_images(
                    files, exclude=exact_dups, threshold=threshold
                )
        except OSError as exc:
            self.root.after(0, self._on_scan_error, str(exc))
            return
        self.root.after(0, self._on_scan_done, result, similar)

    def _on_scan_error(self, message: str) -> None:
        self.scan_btn.configure(state=tk.NORMAL)
        self.status_var.set("Scan failed.")
        messagebox.showerror("Scan Error", message)

    def _on_scan_done(
        self,
        result: ScanResult,
        similar: tuple[SimilarImageGroup, ...],
    ) -> None:
        self.scan_btn.configure(state=tk.NORMAL)
        self._populate_exact(result)
        self._populate_similar(similar)
        self._populate_conflicts(result)
        dup_count = sum(len(g.duplicates) for g in result.groups)
        reclaim = format_bytes(sum(g.size * len(g.duplicates) for g in result.groups))
        self.status_var.set(
            f"Found {dup_count} exact duplicate(s) ({reclaim}), "
            f"{len(similar)} similar image group(s), "
            f"{len(result.conflicts)} name conflict(s)."
        )

    def _populate_exact(self, result: ScanResult) -> None:
        self.exact_tree.delete(*self.exact_tree.get_children())
        self.exact_paths.clear()
        for group in result.groups:
            size_label = format_bytes(group.size)
            self.exact_tree.insert(
                "", tk.END, values=("KEEP", size_label, str(group.keep))
            )
            for dup in group.duplicates:
                item_id = self.exact_tree.insert(
                    "", tk.END, values=("DUP", size_label, str(dup))
                )
                self.exact_paths[item_id] = dup

    def _populate_similar(self, groups: tuple[SimilarImageGroup, ...]) -> None:
        self.similar_tree.delete(*self.similar_tree.get_children())
        self.similar_paths.clear()
        for group in groups:
            self.similar_tree.insert(
                "", tk.END, values=("KEEP", "0", str(group.keep))
            )
            for dup in group.duplicates:
                item_id = self.similar_tree.insert(
                    "",
                    tk.END,
                    values=("SIMILAR", str(group.max_distance), str(dup)),
                )
                self.similar_paths[item_id] = dup

    def _populate_conflicts(self, result: ScanResult) -> None:
        self.conflict_tree.delete(*self.conflict_tree.get_children())
        for conflict in result.conflicts:
            self.conflict_tree.insert(
                "",
                tk.END,
                values=(str(conflict.base_file), str(conflict.copy_file)),
            )

    def _active_tree_and_map(self) -> tuple[ttk.Treeview, dict[str, Path]] | None:
        tab_index = self.notebook.index(self.notebook.select())
        if tab_index == 0:
            return self.exact_tree, self.exact_paths
        if tab_index == 1:
            return self.similar_tree, self.similar_paths
        return None

    def _select_all_duplicates(self) -> None:
        active = self._active_tree_and_map()
        if active is None:
            return
        tree, path_map = active
        tree.selection_set(tuple(path_map.keys()))

    def _selected_paths(self) -> list[Path]:
        active = self._active_tree_and_map()
        if active is None:
            return []
        tree, path_map = active
        return [path_map[item] for item in tree.selection() if item in path_map]

    def _remove_items(self, paths: list[Path]) -> None:
        target_set = set(paths)
        for tree, path_map in (
            (self.exact_tree, self.exact_paths),
            (self.similar_tree, self.similar_paths),
        ):
            for item_id, path in list(path_map.items()):
                if path in target_set:
                    tree.delete(item_id)
                    del path_map[item_id]

    def _action_recycle(self) -> None:
        paths = self._selected_paths()
        if not paths:
            messagebox.showinfo("DupliRM", "Select duplicate rows first.")
            return
        try:
            recycle_paths(paths)
        except (OSError, RuntimeError) as exc:
            messagebox.showerror("Recycle Bin Error", str(exc))
            return
        self._remove_items(paths)
        self.status_var.set(f"Moved {len(paths)} file(s) to Recycle Bin.")

    def _action_quarantine(self) -> None:
        paths = self._selected_paths()
        if not paths:
            messagebox.showinfo("DupliRM", "Select duplicate rows first.")
            return
        dest = filedialog.askdirectory(title="Select quarantine folder")
        if not dest:
            return
        quarantine_paths(paths, Path(dest).resolve())
        self._remove_items(paths)
        self.status_var.set(f"Moved {len(paths)} file(s) to {dest}.")

    def _action_delete(self) -> None:
        paths = self._selected_paths()
        if not paths:
            messagebox.showinfo("DupliRM", "Select duplicate rows first.")
            return
        confirmed = messagebox.askyesno(
            "Confirm Permanent Delete",
            f"Permanently delete {len(paths)} selected file(s)?",
        )
        if not confirmed:
            return
        delete_paths(paths)
        self._remove_items(paths)
        self.status_var.set(f"Deleted {len(paths)} file(s) permanently.")


def launch_gui() -> int:
    """Start the DupliRM desktop application."""
    root = tk.Tk()
    DupliRMApp(root)
    root.mainloop()
    return 0
