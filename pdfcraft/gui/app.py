"""
PDFCraft GUI Application - A tkinter-based graphical interface for PDF operations.

This module provides a user-friendly desktop GUI for all PDFCraft operations,
including merging, splitting, compressing, watermarking, encrypting/decrypting,
rotating, viewing info, and extracting text.

Usage:
    python -m pdfcraft.gui.app
    # or
    pdfcraft gui
"""

import os
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from typing import List, Optional

try:
    from pdfcraft.core.engine import PDFEngine
    from pdfcraft.exceptions import (
        PDFCraftError,
        PDFFileError,
        PDFPasswordError,
        PDFRangeError,
    )
except ImportError:
    print(
        "Error: Cannot import pdfcraft. "
        "Please install pdfcraft first: pip install -e ."
    )
    sys.exit(1)


class PDFCraftGUI:
    """Main GUI application class for PDFCraft."""

    # Color scheme
    BG_COLOR = "#f5f6fa"
    PRIMARY_COLOR = "#2c3e50"
    ACCENT_COLOR = "#3498db"
    SUCCESS_COLOR = "#27ae60"
    DANGER_COLOR = "#e74c3c"
    WARNING_COLOR = "#f39c12"
    TEXT_COLOR = "#2c3e50"
    LIGHT_COLOR = "#ecf0f1"

    def __init__(self) -> None:
        """Initialize the GUI application."""
        self.root = tk.Tk()
        self.root.title("PDFCraft - PDF Toolbox")
        self.root.geometry("700x580")
        self.root.minsize(600, 500)
        self.root.configure(bg=self.BG_COLOR)

        self.engine = PDFEngine()
        self.selected_files: List[str] = []
        self.output_dir: Optional[str] = None

        self._setup_styles()
        self._build_ui()

    # ------------------------------------------------------------------
    # UI Setup
    # ------------------------------------------------------------------

    def _setup_styles(self) -> None:
        """Configure ttk styles for a modern look."""
        style = ttk.Style()
        style.theme_use("clam")

        style.configure(
            "Title.TLabel",
            background=self.BG_COLOR,
            foreground=self.PRIMARY_COLOR,
            font=("Helvetica", 18, "bold"),
        )
        style.configure(
            "Subtitle.TLabel",
            background=self.BG_COLOR,
            foreground="#7f8c8d",
            font=("Helvetica", 10),
        )
        style.configure(
            "Status.TLabel",
            background=self.LIGHT_COLOR,
            foreground=self.TEXT_COLOR,
            font=("Helvetica", 9),
            padding=(10, 5),
        )
        style.configure(
            "FileList.TLabel",
            background="white",
            foreground=self.TEXT_COLOR,
            font=("Helvetica", 9),
            padding=(10, 5),
        )
        style.configure(
            "Primary.TButton",
            font=("Helvetica", 10),
            padding=(8, 4),
        )
        style.configure(
            "Action.TButton",
            font=("Helvetica", 9, "bold"),
            padding=(10, 6),
        )
        style.configure(
            "Green.Horizontal.TProgressbar",
            troughcolor=self.LIGHT_COLOR,
            background=self.SUCCESS_COLOR,
            thickness=20,
        )

    def _build_ui(self) -> None:
        """Build the complete user interface."""
        # Main container
        main_frame = ttk.Frame(self.root, padding=15)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Title
        ttk.Label(
            main_frame,
            text="PDFCraft",
            style="Title.TLabel",
        ).pack(anchor=tk.W)

        ttk.Label(
            main_frame,
            text="A lightweight local PDF toolbox",
            style="Subtitle.TLabel",
        ).pack(anchor=tk.W, pady=(0, 15))

        # File selection section
        file_frame = ttk.LabelFrame(
            main_frame,
            text="Files",
            padding=10,
        )
        file_frame.pack(fill=tk.X, pady=(0, 10))

        file_btn_frame = ttk.Frame(file_frame)
        file_btn_frame.pack(fill=tk.X)

        ttk.Button(
            file_btn_frame,
            text="Select PDF Files",
            command=self._select_files,
            style="Primary.TButton",
        ).pack(side=tk.LEFT, padx=(0, 5))

        ttk.Button(
            file_btn_frame,
            text="Clear",
            command=self._clear_files,
            style="Primary.TButton",
        ).pack(side=tk.LEFT)

        self.file_list_label = ttk.Label(
            file_frame,
            text="No files selected",
            style="FileList.TLabel",
            anchor=tk.W,
        )
        self.file_list_label.pack(fill=tk.X, pady=(5, 0))

        # Output directory section
        output_frame = ttk.LabelFrame(
            main_frame,
            text="Output Directory",
            padding=10,
        )
        output_frame.pack(fill=tk.X, pady=(0, 10))

        output_btn_frame = ttk.Frame(output_frame)
        output_btn_frame.pack(fill=tk.X)

        ttk.Button(
            output_btn_frame,
            text="Choose Output Folder",
            command=self._select_output_dir,
            style="Primary.TButton",
        ).pack(side=tk.LEFT)

        self.output_label = ttk.Label(
            output_btn_frame,
            text="Default: same as input file",
            style="FileList.TLabel",
        )
        self.output_label.pack(side=tk.LEFT, padx=(10, 0))

        # Operation buttons section
        ops_frame = ttk.LabelFrame(
            main_frame,
            text="Operations",
            padding=10,
        )
        ops_frame.pack(fill=tk.X, pady=(0, 10))

        # Row 1
        row1 = ttk.Frame(ops_frame)
        row1.pack(fill=tk.X, pady=2)

        ttk.Button(
            row1, text="Merge", command=self._do_merge,
            style="Action.TButton",
        ).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        ttk.Button(
            row1, text="Split", command=self._do_split,
            style="Action.TButton",
        ).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        ttk.Button(
            row1, text="Compress", command=self._do_compress,
            style="Action.TButton",
        ).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        # Row 2
        row2 = ttk.Frame(ops_frame)
        row2.pack(fill=tk.X, pady=2)

        ttk.Button(
            row2, text="Watermark", command=self._do_watermark,
            style="Action.TButton",
        ).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        ttk.Button(
            row2, text="Encrypt", command=self._do_encrypt,
            style="Action.TButton",
        ).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        ttk.Button(
            row2, text="Decrypt", command=self._do_decrypt,
            style="Action.TButton",
        ).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        # Row 3
        row3 = ttk.Frame(ops_frame)
        row3.pack(fill=tk.X, pady=2)

        ttk.Button(
            row3, text="Rotate", command=self._do_rotate,
            style="Action.TButton",
        ).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        ttk.Button(
            row3, text="Info", command=self._do_info,
            style="Action.TButton",
        ).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        ttk.Button(
            row3, text="Extract Text", command=self._do_extract_text,
            style="Action.TButton",
        ).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)

        # Progress bar
        progress_frame = ttk.Frame(main_frame)
        progress_frame.pack(fill=tk.X, pady=(0, 5))

        self.progress = ttk.Progressbar(
            progress_frame,
            mode="determinate",
            style="Green.Horizontal.TProgressbar",
        )
        self.progress.pack(fill=tk.X)

        # Status bar
        self.status_label = ttk.Label(
            main_frame,
            text="Ready",
            style="Status.TLabel",
            anchor=tk.W,
        )
        self.status_label.pack(fill=tk.X)

    # ------------------------------------------------------------------
    # File / Directory Selection
    # ------------------------------------------------------------------

    def _select_files(self) -> None:
        """Open a file dialog to select PDF files."""
        files = filedialog.askopenfilenames(
            title="Select PDF Files",
            filetypes=[("PDF Files", "*.pdf"), ("All Files", "*.*")],
        )
        if files:
            self.selected_files = list(files)
            self._update_file_list()

    def _clear_files(self) -> None:
        """Clear the selected files list."""
        self.selected_files = []
        self._update_file_list()

    def _update_file_list(self) -> None:
        """Update the file list label."""
        if not self.selected_files:
            self.file_list_label.config(text="No files selected")
        elif len(self.selected_files) == 1:
            self.file_list_label.config(
                text=f"1 file: {Path(self.selected_files[0]).name}"
            )
        else:
            self.file_list_label.config(
                text=f"{len(self.selected_files)} files selected"
            )

    def _select_output_dir(self) -> None:
        """Open a directory dialog to select the output folder."""
        directory = filedialog.askdirectory(title="Choose Output Directory")
        if directory:
            self.output_dir = directory
            self.output_label.config(text=directory)

    def _get_output_dir(self) -> str:
        """Return the selected output directory or default to input dir."""
        if self.output_dir:
            return self.output_dir
        if self.selected_files:
            return str(Path(self.selected_files[0]).parent)
        return os.getcwd()

    # ------------------------------------------------------------------
    # Status / Progress Helpers
    # ------------------------------------------------------------------

    def _set_status(self, message: str) -> None:
        """Update the status bar message."""
        self.status_label.config(text=message)
        self.root.update_idletasks()

    def _set_progress(self, value: int) -> None:
        """Update the progress bar (0-100)."""
        self.progress["value"] = value
        self.root.update_idletasks()

    def _make_progress_callback(self):
        """Create a progress callback for the engine."""
        def callback(current: int, total: int, message: str = "") -> None:
            if total > 0:
                pct = int(current / total * 100)
            else:
                pct = 0
            self._set_progress(pct)
            if message:
                self._set_status(message)
        return callback

    def _run_in_thread(self, func, *args, **kwargs):
        """Run a function in a background thread to keep the GUI responsive."""
        thread = threading.Thread(
            target=func,
            args=args,
            kwargs=kwargs,
            daemon=True,
        )
        thread.start()

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def _require_single_file(self) -> Optional[str]:
        """Require exactly one selected file. Returns the path or None."""
        if len(self.selected_files) != 1:
            messagebox.showwarning(
                "Selection Required",
                "Please select exactly one PDF file for this operation.",
            )
            return None
        return self.selected_files[0]

    def _require_files(self, min_count: int = 1) -> bool:
        """Require at least min_count selected files."""
        if len(self.selected_files) < min_count:
            messagebox.showwarning(
                "Selection Required",
                f"Please select at least {min_count} PDF file(s).",
            )
            return False
        return True

    # ------------------------------------------------------------------
    # Operation Handlers
    # ------------------------------------------------------------------

    def _do_merge(self) -> None:
        """Handle the Merge button click."""
        if not self._require_files(min_count=2):
            return

        output_dir = self._get_output_dir()
        output_path = os.path.join(
            output_dir,
            Path(self.selected_files[0]).stem + "_merged.pdf",
        )

        def task():
            try:
                self._set_status("Merging PDFs...")
                self._set_progress(0)
                self.engine.merge_pdfs(
                    self.selected_files,
                    output_path,
                    progress=self._make_progress_callback(),
                )
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Success",
                        f"Merged {len(self.selected_files)} files.\n"
                        f"Output: {output_path}",
                    ),
                )
            except PDFCraftError as exc:
                self.root.after(
                    0,
                    lambda: messagebox.showerror("Merge Failed", str(exc)),
                )
            finally:
                self.root.after(0, lambda: self._set_progress(0))
                self.root.after(0, lambda: self._set_status("Ready"))

        self._run_in_thread(task)

    def _do_split(self) -> None:
        """Handle the Split button click."""
        input_path = self._require_single_file()
        if input_path is None:
            return

        output_dir = os.path.join(
            self._get_output_dir(),
            Path(input_path).stem + "_split",
        )

        def task():
            try:
                self._set_status("Splitting PDF...")
                self._set_progress(0)
                results = self.engine.split_pdf(
                    input_path,
                    output_dir,
                    progress=self._make_progress_callback(),
                )
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Success",
                        f"Split into {len(results)} files.\n"
                        f"Output directory: {output_dir}",
                    ),
                )
            except PDFCraftError as exc:
                self.root.after(
                    0,
                    lambda: messagebox.showerror("Split Failed", str(exc)),
                )
            finally:
                self.root.after(0, lambda: self._set_progress(0))
                self.root.after(0, lambda: self._set_status("Ready"))

        self._run_in_thread(task)

    def _do_compress(self) -> None:
        """Handle the Compress button click."""
        input_path = self._require_single_file()
        if input_path is None:
            return

        output_dir = self._get_output_dir()
        output_path = os.path.join(
            output_dir,
            Path(input_path).stem + "_compressed.pdf",
        )

        def task():
            try:
                self._set_status("Compressing PDF...")
                self._set_progress(0)
                self.engine.compress_pdf(
                    input_path,
                    output_path,
                    quality=0.7,
                    progress=self._make_progress_callback(),
                )
                orig_size = os.path.getsize(input_path)
                comp_size = os.path.getsize(output_path)
                ratio = comp_size / orig_size * 100 if orig_size > 0 else 0
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Success",
                        f"Compression complete.\n"
                        f"Original: {orig_size:,} bytes\n"
                        f"Compressed: {comp_size:,} bytes\n"
                        f"Ratio: {ratio:.1f}%",
                    ),
                )
            except PDFCraftError as exc:
                self.root.after(
                    0,
                    lambda: messagebox.showerror("Compress Failed", str(exc)),
                )
            finally:
                self.root.after(0, lambda: self._set_progress(0))
                self.root.after(0, lambda: self._set_status("Ready"))

        self._run_in_thread(task)

    def _do_watermark(self) -> None:
        """Handle the Watermark button click."""
        input_path = self._require_single_file()
        if input_path is None:
            return

        # Ask for watermark text.
        watermark_text = tk.simpledialog.askstring(
            "Watermark",
            "Enter watermark text:",
            parent=self.root,
        )
        if not watermark_text:
            return

        output_dir = self._get_output_dir()
        output_path = os.path.join(
            output_dir,
            Path(input_path).stem + "_watermarked.pdf",
        )

        # Import simpledialog here to avoid issues if not available.
        import tkinter.simpledialog as simpledialog

        watermark_text = simpledialog.askstring(
            "Watermark",
            "Enter watermark text:",
            parent=self.root,
        )
        if not watermark_text:
            return

        def task():
            try:
                self._set_status("Adding watermark...")
                self._set_progress(0)
                self.engine.add_watermark(
                    input_path,
                    output_path,
                    text=watermark_text,
                    opacity=0.3,
                    position="center",
                    progress=self._make_progress_callback(),
                )
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Success",
                        f"Watermark added.\nOutput: {output_path}",
                    ),
                )
            except PDFCraftError as exc:
                self.root.after(
                    0,
                    lambda: messagebox.showerror(
                        "Watermark Failed", str(exc)
                    ),
                )
            finally:
                self.root.after(0, lambda: self._set_progress(0))
                self.root.after(0, lambda: self._set_status("Ready"))

        self._run_in_thread(task)

    def _do_encrypt(self) -> None:
        """Handle the Encrypt button click."""
        input_path = self._require_single_file()
        if input_path is None:
            return

        password = self._ask_password("Encrypt PDF", "Enter encryption password:")
        if not password:
            return

        output_dir = self._get_output_dir()
        output_path = os.path.join(
            output_dir,
            Path(input_path).stem + "_encrypted.pdf",
        )

        def task():
            try:
                self._set_status("Encrypting PDF...")
                self._set_progress(0)
                self.engine.encrypt_pdf(
                    input_path,
                    output_path,
                    password=password,
                    progress=self._make_progress_callback(),
                )
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Success",
                        f"PDF encrypted with AES-256.\nOutput: {output_path}",
                    ),
                )
            except PDFCraftError as exc:
                self.root.after(
                    0,
                    lambda: messagebox.showerror("Encrypt Failed", str(exc)),
                )
            finally:
                self.root.after(0, lambda: self._set_progress(0))
                self.root.after(0, lambda: self._set_status("Ready"))

        self._run_in_thread(task)

    def _do_decrypt(self) -> None:
        """Handle the Decrypt button click."""
        input_path = self._require_single_file()
        if input_path is None:
            return

        password = self._ask_password("Decrypt PDF", "Enter PDF password:")
        if not password:
            return

        output_dir = self._get_output_dir()
        output_path = os.path.join(
            output_dir,
            Path(input_path).stem + "_decrypted.pdf",
        )

        def task():
            try:
                self._set_status("Decrypting PDF...")
                self._set_progress(0)
                self.engine.decrypt_pdf(
                    input_path,
                    output_path,
                    password=password,
                    progress=self._make_progress_callback(),
                )
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Success",
                        f"PDF decrypted.\nOutput: {output_path}",
                    ),
                )
            except PDFCraftError as exc:
                self.root.after(
                    0,
                    lambda: messagebox.showerror("Decrypt Failed", str(exc)),
                )
            finally:
                self.root.after(0, lambda: self._set_progress(0))
                self.root.after(0, lambda: self._set_status("Ready"))

        self._run_in_thread(task)

    def _do_rotate(self) -> None:
        """Handle the Rotate button click."""
        input_path = self._require_single_file()
        if input_path is None:
            return

        output_dir = self._get_output_dir()
        output_path = os.path.join(
            output_dir,
            Path(input_path).stem + "_rotated.pdf",
        )

        def task():
            try:
                self._set_status("Rotating pages...")
                self._set_progress(0)
                self.engine.rotate_pages(
                    input_path,
                    output_path,
                    rotation=90,
                    progress=self._make_progress_callback(),
                )
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Success",
                        f"Rotated all pages by 90 degrees.\n"
                        f"Output: {output_path}",
                    ),
                )
            except PDFCraftError as exc:
                self.root.after(
                    0,
                    lambda: messagebox.showerror("Rotate Failed", str(exc)),
                )
            finally:
                self.root.after(0, lambda: self._set_progress(0))
                self.root.after(0, lambda: self._set_status("Ready"))

        self._run_in_thread(task)

    def _do_info(self) -> None:
        """Handle the Info button click."""
        input_path = self._require_single_file()
        if input_path is None:
            return

        def task():
            try:
                self._set_status("Reading PDF info...")
                info = self.engine.get_info(input_path)

                # Build info text.
                lines = []
                labels = {
                    "title": "Title",
                    "author": "Author",
                    "subject": "Subject",
                    "keywords": "Keywords",
                    "creator": "Creator",
                    "producer": "Producer",
                    "creationDate": "Created",
                    "modDate": "Modified",
                    "page_count": "Pages",
                    "file_size": "File Size",
                    "is_encrypted": "Encrypted",
                    "format": "Format",
                    "version": "Version",
                }
                for key, label in labels.items():
                    value = info.get(key, "")
                    if isinstance(value, bool):
                        value = "Yes" if value else "No"
                    if not value:
                        value = "(empty)"
                    lines.append(f"{label}: {value}")

                info_text = "\n".join(lines)
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "PDF Information",
                        info_text,
                    ),
                )
            except PDFCraftError as exc:
                self.root.after(
                    0,
                    lambda: messagebox.showerror("Info Failed", str(exc)),
                )
            finally:
                self.root.after(0, lambda: self._set_status("Ready"))

        self._run_in_thread(task)

    def _do_extract_text(self) -> None:
        """Handle the Extract Text button click."""
        input_path = self._require_single_file()
        if input_path is None:
            return

        output_dir = self._get_output_dir()
        output_path = os.path.join(
            output_dir,
            Path(input_path).stem + ".txt",
        )

        def task():
            try:
                self._set_status("Extracting text...")
                self._set_progress(0)
                text = self.engine.extract_text(
                    input_path,
                    output_path=output_path,
                    progress=self._make_progress_callback(),
                )
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Success",
                        f"Text extracted ({len(text):,} characters).\n"
                        f"Output: {output_path}",
                    ),
                )
            except PDFCraftError as exc:
                self.root.after(
                    0,
                    lambda: messagebox.showerror(
                        "Extract Text Failed", str(exc)
                    ),
                )
            finally:
                self.root.after(0, lambda: self._set_progress(0))
                self.root.after(0, lambda: self._set_status("Ready"))

        self._run_in_thread(task)

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def _ask_password(self, title: str, prompt: str) -> Optional[str]:
        """Show a password input dialog. Returns the password or None."""
        import tkinter.simpledialog as simpledialog

        password = simpledialog.askstring(
            title,
            prompt,
            show="*",
            parent=self.root,
        )
        return password

    # ------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Start the GUI event loop."""
        self.root.mainloop()


def main() -> None:
    """Entry point for the GUI application."""
    app = PDFCraftGUI()
    app.run()


if __name__ == "__main__":
    main()
