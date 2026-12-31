"""Cross-platform desktop GUI for ris-bridge using Python's built-in tkinter."""

from __future__ import annotations

import os
import platform
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .formats import write_ris_file
from .pipeline import (
    deduplicate_records,
    export_for_zotero,
    format_prisma_markdown,
    load_and_normalize_file,
    write_duplicate_audit_csv,
    write_prisma_json,
)


def _open_folder(folder: Path) -> None:
    target = str(folder.resolve())
    system = platform.system()
    if system == "Windows":
        os.startfile(target)  # type: ignore[attr-defined]
    elif system == "Darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])


class RisBridgeApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"ris-bridge {__version__}")
        self.root.minsize(680, 520)

        self._configure_style()
        self.input_files: list[Path] = []
        self.last_prepare_dir: Path | None = None
        self.last_zotero_dir: Path | None = None
        self._build_ui()

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        available = style.theme_names()
        system = platform.system()
        if system == "Windows" and "vista" in available:
            style.theme_use("vista")
        elif system == "Darwin" and "aqua" in available:
            style.theme_use("aqua")
        elif "clam" in available:
            style.theme_use("clam")

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill=tk.BOTH, expand=True)

        notebook = ttk.Notebook(outer)
        notebook.pack(fill=tk.BOTH, expand=True)

        tab_prepare = ttk.Frame(notebook, padding=12)
        tab_zotero = ttk.Frame(notebook, padding=12)
        notebook.add(tab_prepare, text="1. Databases to ASReview")
        notebook.add(tab_zotero, text="2. ASReview to Zotero")

        self._build_prepare_tab(tab_prepare)
        self._build_zotero_tab(tab_zotero)

    @staticmethod
    def _append_log(widget: tk.Text, message: str, clear: bool = False) -> None:
        widget.configure(state=tk.NORMAL)
        if clear:
            widget.delete("1.0", tk.END)
        widget.insert(tk.END, message + "\n")
        widget.see(tk.END)
        widget.configure(state=tk.DISABLED)

    # ------------------------------------------------------------------
    # Tab 1: Databases -> ASReview
    # ------------------------------------------------------------------
    def _build_prepare_tab(self, parent: ttk.Frame) -> None:
        ttk.Label(
            parent,
            text="Combine exports from PubMed (.txt/.nbib/PMID list), Scopus, SciELO, and LILACS (.ris) into one clean file for ASReview.",
        ).pack(anchor=tk.W, pady=(0, 8))

        ttk.Label(parent, text="1. Select your exported database files:").pack(anchor=tk.W, pady=(0, 4))

        list_frame = ttk.Frame(parent)
        list_frame.pack(fill=tk.BOTH, expand=False, pady=(0, 8))

        self.files_listbox = tk.Listbox(list_frame, height=6, selectmode=tk.EXTENDED)
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.files_listbox.yview)
        self.files_listbox.configure(yscrollcommand=scrollbar.set)
        self.files_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        btn_row = ttk.Frame(parent)
        btn_row.pack(fill=tk.X, pady=(0, 10))
        ttk.Button(btn_row, text="Add files...", command=self._add_input_files).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btn_row, text="Remove selected", command=self._remove_selected_files).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btn_row, text="Clear", command=self._clear_files).pack(side=tk.LEFT)

        out_row = ttk.Frame(parent)
        out_row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(out_row, text="Output RIS:").pack(side=tk.LEFT, padx=(0, 8))
        self.prepare_out_var = tk.StringVar()
        ttk.Entry(out_row, textvariable=self.prepare_out_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ttk.Button(out_row, text="Browse...", command=self._browse_prepare_output).pack(side=tk.LEFT)

        opts = ttk.Frame(parent)
        opts.pack(fill=tk.X, pady=(0, 10))
        self.var_prisma_md = tk.BooleanVar(value=True)
        self.var_audit_csv = tk.BooleanVar(value=True)
        self.var_prisma_json = tk.BooleanVar(value=False)
        self.var_no_dedup = tk.BooleanVar(value=False)

        ttk.Checkbutton(opts, text="PRISMA 2020 report (.md)", variable=self.var_prisma_md).grid(row=0, column=0, sticky=tk.W, padx=(0, 16))
        ttk.Checkbutton(opts, text="Duplicate audit (.csv)", variable=self.var_audit_csv).grid(row=0, column=1, sticky=tk.W, padx=(0, 16))
        ttk.Checkbutton(opts, text="PRISMA JSON (.json)", variable=self.var_prisma_json).grid(row=1, column=0, sticky=tk.W, padx=(0, 16), pady=(4, 0))
        ttk.Checkbutton(opts, text="Skip deduplication", variable=self.var_no_dedup).grid(row=1, column=1, sticky=tk.W, pady=(4, 0))

        act_row = ttk.Frame(parent)
        act_row.pack(fill=tk.X, pady=(0, 8))
        self.btn_run_prepare = ttk.Button(act_row, text="Prepare for ASReview", command=self._run_prepare)
        self.btn_run_prepare.pack(side=tk.LEFT, padx=(0, 8))
        self.btn_open_prepare_dir = ttk.Button(
            act_row,
            text="Open output folder",
            state=tk.DISABLED,
            command=lambda: self.last_prepare_dir and _open_folder(self.last_prepare_dir),
        )
        self.btn_open_prepare_dir.pack(side=tk.LEFT)

        self.prepare_log = tk.Text(parent, height=9, state=tk.DISABLED, wrap=tk.WORD)
        self.prepare_log.pack(fill=tk.BOTH, expand=True)

    def _add_input_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Select bibliographic export files",
            filetypes=[
                ("Bibliographic files", "*.ris *.txt *.nbib"),
                ("RIS files", "*.ris"),
                ("PubMed / Text files", "*.txt *.nbib"),
                ("All files", "*.*"),
            ],
        )
        if not paths:
            return
        existing = set(self.input_files)
        for p in paths:
            path_obj = Path(p)
            if path_obj not in existing:
                self.input_files.append(path_obj)
                self.files_listbox.insert(tk.END, str(path_obj))
                existing.add(path_obj)

        if self.input_files and not self.prepare_out_var.get().strip():
            self.prepare_out_var.set(str(self.input_files[0].parent / "asreview_ready.ris"))

    def _remove_selected_files(self) -> None:
        for idx in reversed(self.files_listbox.curselection()):
            self.files_listbox.delete(idx)
            del self.input_files[idx]

    def _clear_files(self) -> None:
        self.files_listbox.delete(0, tk.END)
        self.input_files.clear()

    def _browse_prepare_output(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Save cleaned RIS for ASReview",
            defaultextension=".ris",
            initialfile="asreview_ready.ris",
            filetypes=[("RIS files", "*.ris"), ("All files", "*.*")],
        )
        if path:
            self.prepare_out_var.set(path)

    def _run_prepare(self) -> None:
        if not self.input_files:
            messagebox.showwarning("Missing input", "Add at least one .ris or PubMed .txt file.")
            return
        out_str = self.prepare_out_var.get().strip()
        if not out_str:
            messagebox.showwarning("Missing output", "Choose an output .ris file path.")
            return

        out_path = Path(out_str)
        files_snapshot = list(self.input_files)
        gen_md = self.var_prisma_md.get()
        gen_csv = self.var_audit_csv.get()
        gen_json = self.var_prisma_json.get()
        no_dedup = self.var_no_dedup.get()

        self.btn_run_prepare.configure(state=tk.DISABLED)
        self.btn_open_prepare_dir.configure(state=tk.DISABLED)
        self._append_log(self.prepare_log, "Processing files...", clear=True)

        def worker() -> None:
            try:
                all_records = []
                for path in files_snapshot:
                    normalized, detected_db, encoding = load_and_normalize_file(path)
                    all_records.extend(normalized)
                    self.root.after(
                        0,
                        self._append_log,
                        self.prepare_log,
                        f"Loaded {path.name}: {len(normalized)} records (source={detected_db.value}, encoding={encoding})",
                    )

                kept, report = deduplicate_records(all_records, skip_dedup=no_dedup)
                write_ris_file(kept, out_path)

                if gen_md:
                    out_path.with_name(f"{out_path.stem}_prisma.md").write_text(
                        format_prisma_markdown(report), encoding="utf-8"
                    )
                if gen_csv and not no_dedup:
                    write_duplicate_audit_csv(report, out_path.with_name(f"{out_path.stem}_audit.csv"))
                if gen_json:
                    write_prisma_json(report, out_path.with_name(f"{out_path.stem}_prisma.json"))

                lines = [
                    "",
                    "PRISMA 2020 Summary:",
                    f"  Identified:         {report.total_identified}",
                    f"  Duplicates removed: {report.total_duplicates_removed}",
                    f"  Ready for ASReview: {report.total_after_dedup}",
                    "",
                    "By database:",
                ]
                for src, st in report.by_source.items():
                    lines.append(
                        f"  {src.upper():<7} identified={st.records_identified}, "
                        f"duplicates={st.duplicates_removed}, retained={st.records_retained}"
                    )
                lines.append(f"\nSaved: {out_path}")
                summary = "\n".join(lines)

                def on_success() -> None:
                    self._append_log(self.prepare_log, summary)
                    self.last_prepare_dir = out_path.parent
                    self.btn_run_prepare.configure(state=tk.NORMAL)
                    self.btn_open_prepare_dir.configure(state=tk.NORMAL)

                self.root.after(0, on_success)
            except Exception as exc:
                def on_error() -> None:
                    self._append_log(self.prepare_log, f"Error: {exc}")
                    self.btn_run_prepare.configure(state=tk.NORMAL)
                    messagebox.showerror("Processing failed", str(exc))

                self.root.after(0, on_error)

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------------
    # Tab 2: ASReview -> Zotero
    # ------------------------------------------------------------------
    def _build_zotero_tab(self, parent: ttk.Frame) -> None:
        ttk.Label(
            parent,
            text="Convert ASReview screening decisions (Notes) into Zotero Tags, then import the output file in Zotero (File > Import).",
        ).pack(anchor=tk.W, pady=(0, 10))

        in_row = ttk.Frame(parent)
        in_row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(in_row, text="ASReview RIS:").pack(side=tk.LEFT, padx=(0, 8))
        self.zotero_in_var = tk.StringVar()
        ttk.Entry(in_row, textvariable=self.zotero_in_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ttk.Button(in_row, text="Browse...", command=self._browse_zotero_input).pack(side=tk.LEFT)

        out_row = ttk.Frame(parent)
        out_row.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(out_row, text="Output RIS:").pack(side=tk.LEFT, padx=(0, 16))
        self.zotero_out_var = tk.StringVar()
        ttk.Entry(out_row, textvariable=self.zotero_out_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ttk.Button(out_row, text="Browse...", command=self._browse_zotero_output).pack(side=tk.LEFT)

        prefix_row = ttk.Frame(parent)
        prefix_row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(prefix_row, text="Tag prefix:").pack(side=tk.LEFT, padx=(0, 8))
        self.zotero_prefix_var = tk.StringVar(value="ASReview:")
        ttk.Entry(prefix_row, textvariable=self.zotero_prefix_var, width=20).pack(side=tk.LEFT)

        opts = ttk.Frame(parent)
        opts.pack(fill=tk.X, pady=(0, 10))
        self.var_only_relevant = tk.BooleanVar(value=False)
        self.var_keep_notes = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="Export only Relevant records", variable=self.var_only_relevant).pack(anchor=tk.W)
        ttk.Checkbutton(opts, text="Keep raw asreview_* markers in N1 notes", variable=self.var_keep_notes).pack(anchor=tk.W, pady=(4, 0))

        act_row = ttk.Frame(parent)
        act_row.pack(fill=tk.X, pady=(0, 8))
        self.btn_run_zotero = ttk.Button(act_row, text="Convert for Zotero", command=self._run_zotero)
        self.btn_run_zotero.pack(side=tk.LEFT, padx=(0, 8))
        self.btn_open_zotero_dir = ttk.Button(
            act_row,
            text="Open output folder",
            state=tk.DISABLED,
            command=lambda: self.last_zotero_dir and _open_folder(self.last_zotero_dir),
        )
        self.btn_open_zotero_dir.pack(side=tk.LEFT)

        self.zotero_log = tk.Text(parent, height=11, state=tk.DISABLED, wrap=tk.WORD)
        self.zotero_log.pack(fill=tk.BOTH, expand=True)

    def _browse_zotero_input(self) -> None:
        path = filedialog.askopenfilename(
            title="Select ASReview exported RIS file",
            filetypes=[("RIS files", "*.ris"), ("All files", "*.*")],
        )
        if path:
            self.zotero_in_var.set(path)
            in_p = Path(path)
            self.zotero_out_var.set(str(in_p.with_name(f"{in_p.stem}_zotero.ris")))

    def _browse_zotero_output(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Save Zotero-ready RIS",
            defaultextension=".ris",
            initialfile="zotero_ready.ris",
            filetypes=[("RIS files", "*.ris"), ("All files", "*.*")],
        )
        if path:
            self.zotero_out_var.set(path)

    def _run_zotero(self) -> None:
        in_str = self.zotero_in_var.get().strip()
        out_str = self.zotero_out_var.get().strip()
        if not in_str or not Path(in_str).exists():
            messagebox.showwarning("Missing input", "Select a valid ASReview .ris file.")
            return
        if not out_str:
            messagebox.showwarning("Missing output", "Choose an output .ris file path.")
            return

        in_path = Path(in_str)
        out_path = Path(out_str)
        prefix = self.zotero_prefix_var.get()
        only_rel = self.var_only_relevant.get()
        keep_notes = self.var_keep_notes.get()

        self.btn_run_zotero.configure(state=tk.DISABLED)
        self.btn_open_zotero_dir.configure(state=tk.DISABLED)
        self._append_log(self.zotero_log, "Converting...", clear=True)

        def worker() -> None:
            try:
                converted, stats, encoding = export_for_zotero(
                    in_path,
                    out_path,
                    tag_prefix=prefix,
                    keep_decision_notes=keep_notes,
                    only_relevant=only_rel,
                )
                summary = "\n".join(
                    [
                        f"Parsed: {stats.total_records} records (encoding={encoding})",
                        f"  Relevant:        {stats.relevant_count}",
                        f"  Irrelevant:      {stats.irrelevant_count}",
                        f"  Unlabeled:       {stats.unlabeled_count}",
                        f"  Preserved notes: {stats.preserved_user_notes}",
                        "",
                        f"Exported {len(converted)} records to: {out_path}",
                    ]
                )

                def on_success() -> None:
                    self._append_log(self.zotero_log, summary)
                    self.last_zotero_dir = out_path.parent
                    self.btn_run_zotero.configure(state=tk.NORMAL)
                    self.btn_open_zotero_dir.configure(state=tk.NORMAL)

                self.root.after(0, on_success)
            except Exception as exc:
                def on_error() -> None:
                    self._append_log(self.zotero_log, f"Error: {exc}")
                    self.btn_run_zotero.configure(state=tk.NORMAL)
                    messagebox.showerror("Conversion failed", str(exc))

                self.root.after(0, on_error)

        threading.Thread(target=worker, daemon=True).start()


def main() -> int:
    root = tk.Tk()
    RisBridgeApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
