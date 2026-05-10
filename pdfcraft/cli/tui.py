"""
PDFCraft TUI - Interactive text-based user interface.

Provides a simple menu-driven interface for all PDFCraft operations,
using Rich for formatted output and prompt_toolkit for input handling
with tab completion.

Usage:
    from pdfcraft.cli.tui import run_tui
    run_tui()
"""

import os
import sys
from pathlib import Path
from typing import List, Optional, Callable

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn
from rich import box

from pdfcraft.core.engine import PDFEngine
from pdfcraft.core.batch import BatchProcessor
from pdfcraft.exceptions import (
    PDFCraftError,
    PDFFileError,
    PDFPasswordError,
    PDFRangeError,
    PDFConversionError,
)
from pdfcraft.utils.helpers import (
    get_file_size,
    format_file_size,
    generate_output_path,
)

# ---------------------------------------------------------------------------
# Global objects
# ---------------------------------------------------------------------------

console = Console()
engine = PDFEngine()


# ---------------------------------------------------------------------------
# Prompt helpers
# ---------------------------------------------------------------------------


def _prompt(message: str, default: str = "") -> str:
    """Prompt the user for input with an optional default value."""
    try:
        from prompt_toolkit import prompt as pt_prompt
        from prompt_toolkit.completion import PathCompleter

        completer = PathCompleter()
        result = pt_prompt(
            f"  {message}: ",
            default=default,
            completer=completer,
        )
        return result.strip()
    except (ImportError, EOFError, KeyboardInterrupt):
        # Fallback to plain input if prompt_toolkit is unavailable.
        try:
            result = input(f"  {message}: ").strip()
            return result
        except (EOFError, KeyboardInterrupt):
            return ""


def _prompt_password(message: str) -> str:
    """Prompt the user for a password (hidden input)."""
    try:
        import getpass
        return getpass.getpass(f"  {message}: ")
    except (EOFError, KeyboardInterrupt):
        return ""


def _prompt_choice(message: str, choices: List[str]) -> str:
    """Prompt the user to pick from a list of choices."""
    console.print(f"  [bold cyan]{message}[/bold cyan]")
    for i, choice in enumerate(choices, 1):
        console.print(f"    [dim]{i}.[/dim] {choice}")
    while True:
        raw = _prompt("Enter choice number")
        if not raw:
            return ""
        try:
            idx = int(raw)
            if 1 <= idx <= len(choices):
                return choices[idx - 1]
        except ValueError:
            pass
        console.print(f"    [red]Invalid choice. Please enter 1-{len(choices)}.[/red]")


def _prompt_yes_no(message: str, default: bool = True) -> bool:
    """Prompt the user for a yes/no answer."""
    hint = "Y/n" if default else "y/N"
    raw = _prompt(f"{message} ({hint})").lower()
    if not raw:
        return default
    return raw in ("y", "yes")


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------


def _clear_screen() -> None:
    """Clear the terminal screen."""
    os.system("clear 2>/dev/null || cls 2>/dev/null")


def _show_banner() -> None:
    """Display the PDFCraft TUI banner."""
    console.print()
    console.print(
        Panel(
            Text(
                "  PDFCraft - Interactive PDF Toolbox  \n"
                "  Merge / Split / Convert / Compress  \n"
                "  Watermark / Encrypt / Rotate / Crop  \n"
                "  Extract / Metadata / Batch Process   ",
                style="bold white",
                justify="center",
            ),
            title="[bold cyan]PDFCraft TUI[/bold cyan]",
            subtitle="[dim]Type 'q' or select 0 to exit[/dim]",
            border_style="bright_cyan",
            box=box.DOUBLE,
        )
    )
    console.print()


def _show_error(title: str, detail: str) -> None:
    """Display an error panel."""
    console.print()
    console.print(
        Panel(
            Text(detail, style="white"),
            title=f"[bold red]:x: {title}[/bold red]",
            border_style="red",
            box=box.ROUNDED,
        )
    )
    console.print()


def _show_success(title: str, detail: str) -> None:
    """Display a success panel."""
    console.print()
    console.print(
        Panel(
            Text(detail, style="white"),
            title=f"[bold green]:white_check_mark: {title}[/bold green]",
            border_style="green",
            box=box.ROUNDED,
        )
    )


def _show_info_table(title: str, rows: List[tuple]) -> None:
    """Display a key-value information table."""
    table = Table(
        title=title,
        box=box.ROUNDED,
        show_header=False,
        title_style="bold cyan",
    )
    table.add_column("Property", style="bold cyan", width=20)
    table.add_column("Value", style="white")
    for key, value in rows:
        table.add_row(key, str(value))
    console.print(table)
    console.print()


def _show_size_comparison(original_path: str, result_path: str) -> None:
    """Show a before/after file size comparison."""
    orig_size = get_file_size(original_path)
    result_size = get_file_size(result_path)
    orig_bytes = Path(original_path).stat().st_size
    result_bytes = Path(result_path).stat().st_size
    ratio = (result_bytes / orig_bytes * 100) if orig_bytes > 0 else 100.0

    table = Table(
        title="File Size Comparison",
        box=box.SIMPLE,
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("Metric", style="bold")
    table.add_column("Value", justify="right")
    table.add_row("Original", orig_size)
    table.add_row("Result", result_size)
    table.add_row("Ratio", f"{ratio:.1f}%")
    console.print(table)
    console.print()


def _make_progress() -> Progress:
    """Create a Rich Progress bar."""
    return Progress(
        SpinnerColumn(spinner_name="dots"),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(bar_width=40),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        console=console,
    )


def _wait_continue() -> None:
    """Wait for the user to press Enter to continue."""
    try:
        input("\n  Press Enter to continue...")
    except (EOFError, KeyboardInterrupt):
        pass


# ---------------------------------------------------------------------------
# Operation handlers
# ---------------------------------------------------------------------------


def _op_merge() -> None:
    """Handle the merge operation."""
    console.print("\n  [bold]Merge PDFs[/bold]\n")
    raw = _prompt("Enter PDF file paths (comma-separated)")
    if not raw:
        console.print("  [red]Cancelled.[/red]")
        return
    files = [f.strip() for f in raw.split(",") if f.strip()]
    if len(files) < 2:
        _show_error("Merge", "Please provide at least 2 files.")
        return

    bookmarks = _prompt_yes_no("Create bookmarks from filenames?", default=True)
    output = _prompt("Output file path", generate_output_path(files[0], "_merged"))
    if not output:
        output = generate_output_path(files[0], "_merged")

    progress = _make_progress()
    with progress:
        task = progress.add_task("Merging...", total=len(files))

        def _cb(current, total, message):
            progress.update(task, completed=current, description=message)

        try:
            engine.merge_pdfs(files, output, bookmarks=bookmarks, progress=_cb)
        except (PDFFileError, ValueError) as exc:
            _show_error("Merge failed", str(exc))
            return

    _show_success("Merge complete", f"Merged {len(files)} files\nOutput: {output}")


def _op_split() -> None:
    """Handle the split operation."""
    console.print("\n  [bold]Split PDF[/bold]\n")
    input_path = _prompt("Input PDF path")
    if not input_path:
        console.print("  [red]Cancelled.[/red]")
        return
    output_dir = _prompt("Output directory", generate_output_path(input_path, "_split", ext=""))
    if not output_dir:
        output_dir = generate_output_path(input_path, "_split", ext="")
    ranges = _prompt("Page ranges (e.g. 1-3,5,7-10), leave empty for all pages", "")

    progress = _make_progress()
    with progress:
        task = progress.add_task("Splitting...", total=100)

        def _cb(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            result_paths = engine.split_pdf(
                input_path, output_dir,
                ranges=ranges or None,
                progress=_cb,
            )
        except (PDFFileError, PDFRangeError) as exc:
            _show_error("Split failed", str(exc))
            return

    _show_success("Split complete", f"Created {len(result_paths)} files\nOutput: {output_dir}")


def _op_to_images() -> None:
    """Handle the PDF-to-images operation."""
    console.print("\n  [bold]PDF to Images[/bold]\n")
    input_path = _prompt("Input PDF path")
    if not input_path:
        console.print("  [red]Cancelled.[/red]")
        return
    output_dir = _prompt("Output directory", generate_output_path(input_path, "_images", ext=""))
    if not output_dir:
        output_dir = generate_output_path(input_path, "_images", ext="")
    raw_dpi = _prompt("DPI", "150")
    try:
        dpi = int(raw_dpi) if raw_dpi else 150
    except ValueError:
        dpi = 150
    fmt = _prompt_choice("Image format", ["png", "jpeg", "ppm"])
    if not fmt:
        fmt = "png"

    progress = _make_progress()
    with progress:
        task = progress.add_task("Converting...", total=100)

        def _cb(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            result_paths = engine.pdf_to_images(
                input_path, output_dir, dpi=dpi, fmt=fmt, progress=_cb,
            )
        except (PDFFileError, PDFConversionError, ValueError) as exc:
            _show_error("Conversion failed", str(exc))
            return

    _show_success(
        "Conversion complete",
        f"Converted {len(result_paths)} pages to {fmt.upper()}\nOutput: {output_dir}",
    )


def _op_to_pdf() -> None:
    """Handle the images-to-PDF operation."""
    console.print("\n  [bold]Images to PDF[/bold]\n")
    raw = _prompt("Enter image paths (comma-separated)")
    if not raw:
        console.print("  [red]Cancelled.[/red]")
        return
    images = [f.strip() for f in raw.split(",") if f.strip()]
    if not images:
        console.print("  [red]No images provided.[/red]")
        return
    output = _prompt("Output PDF path", generate_output_path(images[0], "", ext=".pdf"))
    if not output:
        output = generate_output_path(images[0], "", ext=".pdf")

    progress = _make_progress()
    with progress:
        task = progress.add_task("Creating PDF...", total=len(images))

        def _cb(current, total, message):
            progress.update(task, completed=current, description=message)

        try:
            engine.images_to_pdf(images, output, progress=_cb)
        except (PDFFileError, ValueError) as exc:
            _show_error("Conversion failed", str(exc))
            return

    _show_success("PDF created", f"Combined {len(images)} images\nOutput: {output}")


def _op_compress() -> None:
    """Handle the compress operation."""
    console.print("\n  [bold]Compress PDF[/bold]\n")
    input_path = _prompt("Input PDF path")
    if not input_path:
        console.print("  [red]Cancelled.[/red]")
        return
    output = _prompt("Output path", generate_output_path(input_path, "_compressed"))
    if not output:
        output = generate_output_path(input_path, "_compressed")
    raw_q = _prompt("Quality (0.0-1.0)", "0.7")
    try:
        quality = float(raw_q) if raw_q else 0.7
    except ValueError:
        quality = 0.7

    progress = _make_progress()
    with progress:
        task = progress.add_task("Compressing...", total=100)

        def _cb(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            engine.compress_pdf(input_path, output, quality=quality, progress=_cb)
        except (PDFFileError, ValueError) as exc:
            _show_error("Compression failed", str(exc))
            return

    _show_size_comparison(input_path, output)
    _show_success("Compression complete", f"Output: {output}")


def _op_watermark() -> None:
    """Handle the watermark operation."""
    console.print("\n  [bold]Add Watermark[/bold]\n")
    input_path = _prompt("Input PDF path")
    if not input_path:
        console.print("  [red]Cancelled.[/red]")
        return
    output = _prompt("Output path", generate_output_path(input_path, "_watermarked"))
    if not output:
        output = generate_output_path(input_path, "_watermarked")

    wm_type = _prompt_choice("Watermark type", ["Text watermark", "Image watermark"])
    text = ""
    image_path = None
    if wm_type == "Text watermark":
        text = _prompt("Watermark text")
        if not text:
            console.print("  [red]No text provided.[/red]")
            return
    else:
        image_path = _prompt("Watermark image path")
        if not image_path:
            console.print("  [red]No image path provided.[/red]")
            return

    raw_opacity = _prompt("Opacity (0.0-1.0)", "0.3")
    try:
        opacity = float(raw_opacity) if raw_opacity else 0.3
    except ValueError:
        opacity = 0.3

    position = _prompt_choice(
        "Position",
        ["center", "top-left", "top-right", "bottom-left", "bottom-right", "tile"],
    )
    if not position:
        position = "center"

    progress = _make_progress()
    with progress:
        task = progress.add_task("Watermarking...", total=100)

        def _cb(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            engine.add_watermark(
                input_path, output,
                text=text,
                image_path=image_path,
                opacity=opacity,
                position=position,
                progress=_cb,
            )
        except (PDFFileError, ValueError) as exc:
            _show_error("Watermark failed", str(exc))
            return

    _show_success("Watermark applied", f"Output: {output}")


def _op_encrypt() -> None:
    """Handle the encrypt operation."""
    console.print("\n  [bold]Encrypt PDF[/bold]\n")
    input_path = _prompt("Input PDF path")
    if not input_path:
        console.print("  [red]Cancelled.[/red]")
        return
    output = _prompt("Output path", generate_output_path(input_path, "_encrypted"))
    if not output:
        output = generate_output_path(input_path, "_encrypted")
    password = _prompt_password("Enter password")
    if not password:
        console.print("  [red]No password provided.[/red]")
        return

    progress = _make_progress()
    with progress:
        task = progress.add_task("Encrypting...", total=1)

        def _cb(current, total, message):
            progress.update(task, completed=current, description=message)

        try:
            engine.encrypt_pdf(input_path, output, password=password, progress=_cb)
        except (PDFPasswordError, PDFFileError) as exc:
            _show_error("Encryption failed", str(exc))
            return

    _show_success("Encryption complete", f"AES-256 encrypted\nOutput: {output}")


def _op_decrypt() -> None:
    """Handle the decrypt operation."""
    console.print("\n  [bold]Decrypt PDF[/bold]\n")
    input_path = _prompt("Input PDF path")
    if not input_path:
        console.print("  [red]Cancelled.[/red]")
        return
    output = _prompt("Output path", generate_output_path(input_path, "_decrypted"))
    if not output:
        output = generate_output_path(input_path, "_decrypted")
    password = _prompt_password("Enter password")
    if not password:
        console.print("  [red]No password provided.[/red]")
        return

    progress = _make_progress()
    with progress:
        task = progress.add_task("Decrypting...", total=1)

        def _cb(current, total, message):
            progress.update(task, completed=current, description=message)

        try:
            engine.decrypt_pdf(input_path, output, password=password, progress=_cb)
        except (PDFPasswordError, PDFFileError) as exc:
            _show_error("Decryption failed", str(exc))
            return

    _show_success("Decryption complete", f"Output: {output}")


def _op_rotate() -> None:
    """Handle the rotate operation."""
    console.print("\n  [bold]Rotate Pages[/bold]\n")
    input_path = _prompt("Input PDF path")
    if not input_path:
        console.print("  [red]Cancelled.[/red]")
        return
    output = _prompt("Output path", generate_output_path(input_path, "_rotated"))
    if not output:
        output = generate_output_path(input_path, "_rotated")
    raw_angle = _prompt("Rotation angle (degrees, multiple of 90)", "90")
    try:
        angle = int(raw_angle) if raw_angle else 90
    except ValueError:
        angle = 90
    pages_raw = _prompt("Pages to rotate (e.g. 1,3,5-7), leave empty for all", "")

    page_list = None
    if pages_raw:
        page_list = []
        for part in pages_raw.split(","):
            part = part.strip()
            if not part:
                continue
            if "-" in part:
                segs = part.split("-", 1)
                start = int(segs[0].strip())
                end = int(segs[1].strip()) if segs[1].strip() else start
                page_list.extend(range(start, end + 1))
            else:
                page_list.append(int(part))

    progress = _make_progress()
    with progress:
        task = progress.add_task("Rotating...", total=100)

        def _cb(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            engine.rotate_pages(
                input_path, output,
                rotation=angle,
                pages=page_list,
                progress=_cb,
            )
        except (PDFFileError, PDFRangeError, ValueError) as exc:
            _show_error("Rotation failed", str(exc))
            return

    _show_success("Rotation complete", f"Rotated by {angle} degrees\nOutput: {output}")


def _op_crop() -> None:
    """Handle the crop operation."""
    console.print("\n  [bold]Crop Pages[/bold]\n")
    input_path = _prompt("Input PDF path")
    if not input_path:
        console.print("  [red]Cancelled.[/red]")
        return
    output = _prompt("Output path", generate_output_path(input_path, "_cropped"))
    if not output:
        output = generate_output_path(input_path, "_cropped")
    raw_margin = _prompt("Crop margin in points (1pt = 1/72in)", "36")
    try:
        margin = float(raw_margin) if raw_margin else 36
    except ValueError:
        margin = 36
    pages_raw = _prompt("Pages to crop (e.g. 1,3,5-7), leave empty for all", "")

    page_list = None
    if pages_raw:
        page_list = []
        for part in pages_raw.split(","):
            part = part.strip()
            if not part:
                continue
            if "-" in part:
                segs = part.split("-", 1)
                start = int(segs[0].strip())
                end = int(segs[1].strip()) if segs[1].strip() else start
                page_list.extend(range(start, end + 1))
            else:
                page_list.append(int(part))

    progress = _make_progress()
    with progress:
        task = progress.add_task("Cropping...", total=100)

        def _cb(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            engine.crop_pages(
                input_path, output,
                margin=margin,
                pages=page_list,
                progress=_cb,
            )
        except (PDFFileError, PDFRangeError) as exc:
            _show_error("Crop failed", str(exc))
            return

    _show_success("Crop complete", f"Cropped with {margin}pt margin\nOutput: {output}")


def _op_info() -> None:
    """Handle the info operation."""
    console.print("\n  [bold]PDF Information[/bold]\n")
    input_path = _prompt("Input PDF path")
    if not input_path:
        console.print("  [red]Cancelled.[/red]")
        return

    try:
        info = engine.get_info(input_path)
    except PDFFileError as exc:
        _show_error("Info failed", str(exc))
        return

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
    rows = []
    for key, label in labels.items():
        value = info.get(key, "")
        if isinstance(value, bool):
            value = "Yes" if value else "No"
        elif isinstance(value, int):
            value = str(value)
        if not value:
            value = "(empty)"
        rows.append((label, value))

    _show_info_table(f"PDF Info: {Path(input_path).name}", rows)


def _op_meta() -> None:
    """Handle the metadata editing operation."""
    console.print("\n  [bold]Edit Metadata[/bold]\n")
    input_path = _prompt("Input PDF path")
    if not input_path:
        console.print("  [red]Cancelled.[/red]")
        return
    output = _prompt("Output path", generate_output_path(input_path, "_meta"))
    if not output:
        output = generate_output_path(input_path, "_meta")

    metadata = {}
    title = _prompt("Title (leave empty to skip)")
    if title:
        metadata["title"] = title
    author = _prompt("Author (leave empty to skip)")
    if author:
        metadata["author"] = author
    subject = _prompt("Subject (leave empty to skip)")
    if subject:
        metadata["subject"] = subject
    keywords = _prompt("Keywords (leave empty to skip)")
    if keywords:
        metadata["keywords"] = keywords

    if not metadata:
        console.print("  [yellow]No metadata fields specified. Nothing to do.[/yellow]")
        return

    progress = _make_progress()
    with progress:
        task = progress.add_task("Updating metadata...", total=1)

        def _cb(current, total, message):
            progress.update(task, completed=current, description=message)

        try:
            engine.set_info(input_path, output, metadata=metadata, progress=_cb)
        except PDFFileError as exc:
            _show_error("Metadata update failed", str(exc))
            return

    _show_success(
        "Metadata updated",
        f"Fields: {', '.join(metadata.keys())}\nOutput: {output}",
    )


def _op_extract_text() -> None:
    """Handle the text extraction operation."""
    console.print("\n  [bold]Extract Text[/bold]\n")
    input_path = _prompt("Input PDF path")
    if not input_path:
        console.print("  [red]Cancelled.[/red]")
        return
    output = _prompt("Output text file (leave empty to print to console)", "")
    pages_raw = _prompt("Pages to extract (e.g. 1,3,5-7), leave empty for all", "")

    page_list = None
    if pages_raw:
        page_list = []
        for part in pages_raw.split(","):
            part = part.strip()
            if not part:
                continue
            if "-" in part:
                segs = part.split("-", 1)
                start = int(segs[0].strip())
                end = int(segs[1].strip()) if segs[1].strip() else start
                page_list.extend(range(start, end + 1))
            else:
                page_list.append(int(part))

    progress = _make_progress()
    with progress:
        task = progress.add_task("Extracting text...", total=100)

        def _cb(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            text = engine.extract_text(
                input_path,
                output_path=output or None,
                pages=page_list,
                progress=_cb,
            )
        except (PDFFileError, PDFRangeError) as exc:
            _show_error("Text extraction failed", str(exc))
            return

    if output:
        _show_success("Text extracted", f"Saved to: {output}\nCharacters: {len(text):,}")
    else:
        console.print()
        console.print(
            Panel(
                Text(text[:3000], style="white"),
                title="[bold cyan]Extracted Text[/bold cyan]",
                border_style="cyan",
                box=box.ROUNDED,
                subtitle=(
                    f"[dim]{len(text):,} characters"
                    + (" (showing first 3000)" if len(text) > 3000 else "")
                    + "[/dim]"
                ),
            )
        )


def _op_extract_images() -> None:
    """Handle the image extraction operation."""
    console.print("\n  [bold]Extract Images[/bold]\n")
    input_path = _prompt("Input PDF path")
    if not input_path:
        console.print("  [red]Cancelled.[/red]")
        return
    output_dir = _prompt(
        "Output directory",
        generate_output_path(input_path, "_extracted_images", ext=""),
    )
    if not output_dir:
        output_dir = generate_output_path(input_path, "_extracted_images", ext="")

    progress = _make_progress()
    with progress:
        task = progress.add_task("Extracting images...", total=100)

        def _cb(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            result_paths = engine.extract_images(input_path, output_dir, progress=_cb)
        except PDFFileError as exc:
            _show_error("Image extraction failed", str(exc))
            return

    if not result_paths:
        console.print("\n  [yellow]No embedded images found in this PDF.[/yellow]\n")
    else:
        _show_success(
            "Images extracted",
            f"Extracted {len(result_paths)} images\nOutput: {output_dir}",
        )


def _op_batch() -> None:
    """Handle the batch operation."""
    console.print("\n  [bold]Batch Process[/bold]\n")

    command = _prompt_choice(
        "Select operation",
        ["compress", "encrypt", "decrypt", "extract-text", "get-info", "rotate", "watermark"],
    )
    if not command:
        console.print("  [red]Cancelled.[/red]")
        return

    raw = _prompt("Enter PDF file paths (comma-separated)")
    if not raw:
        console.print("  [red]Cancelled.[/red]")
        return
    files = [f.strip() for f in raw.split(",") if f.strip()]
    if not files:
        console.print("  [red]No files provided.[/red]")
        return

    output_dir = _prompt(
        "Output directory",
        generate_output_path(files[0], "_batch_output", ext=""),
    )
    if not output_dir:
        output_dir = generate_output_path(files[0], "_batch_output", ext="")

    raw_workers = _prompt("Number of workers", "4")
    try:
        workers = int(raw_workers) if raw_workers else 4
    except ValueError:
        workers = 4

    # Collect extra kwargs.
    kwargs: dict = {}
    if command == "compress":
        raw_q = _prompt("Quality (0.0-1.0)", "0.7")
        try:
            kwargs["quality"] = float(raw_q) if raw_q else 0.7
        except ValueError:
            kwargs["quality"] = 0.7
    elif command in ("encrypt", "decrypt"):
        password = _prompt_password("Password")
        if not password:
            console.print("  [red]Password required.[/red]")
            return
        kwargs["password"] = password
    elif command == "rotate":
        raw_a = _prompt("Rotation angle", "90")
        try:
            kwargs["rotation"] = int(raw_a) if raw_a else 90
        except ValueError:
            kwargs["rotation"] = 90
    elif command == "watermark":
        text = _prompt("Watermark text")
        if not text:
            console.print("  [red]Watermark text required.[/red]")
            return
        kwargs["text"] = text
        raw_op = _prompt("Opacity (0.0-1.0)", "0.3")
        try:
            kwargs["opacity"] = float(raw_op) if raw_op else 0.3
        except ValueError:
            kwargs["opacity"] = 0.3

    bp = BatchProcessor(max_workers=workers)
    progress = _make_progress()

    with progress:
        task = progress.add_task(f"Batch {command}...", total=len(files))

        def _cb(completed, total, filename, status):
            progress.update(task, completed=completed, description=f"[{status}] {filename}")

        try:
            report = bp.process(
                files, command,
                output_dir=output_dir,
                progress=_cb,
                **kwargs,
            )
        except (ValueError, PDFCraftError) as exc:
            _show_error("Batch failed", str(exc))
            return

    # Show summary table.
    console.print()
    table = Table(
        title="Batch Results",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("Status", width=8)
    table.add_column("File", style="white")
    table.add_column("Output", style="dim")
    table.add_column("Time", justify="right", width=8)

    for r in report.results:
        status_icon = "[green]OK[/green]" if r.success else "[red]FAIL[/red]"
        fname = Path(r.input_file).name
        out = Path(r.output_file).name if r.output_file else "-"
        elapsed = f"{r.elapsed:.1f}s"
        table.add_row(status_icon, fname, out, elapsed)

    console.print(table)
    console.print()

    console.print(
        Panel(
            Text(
                f"Total: {report.total} | "
                f"[green]Succeeded: {report.succeeded}[/green] | "
                f"[red]Failed: {report.failed}[/red] | "
                f"Success rate: {report.success_rate:.1%}",
                style="white",
            ),
            title="[bold]Batch Summary[/bold]",
            border_style="cyan",
            box=box.ROUNDED,
        )
    )


# ---------------------------------------------------------------------------
# Menu definition
# ---------------------------------------------------------------------------

_MENU_ITEMS = [
    ("1",  "Merge PDFs",           _op_merge),
    ("2",  "Split PDF",            _op_split),
    ("3",  "PDF to Images",        _op_to_images),
    ("4",  "Images to PDF",        _op_to_pdf),
    ("5",  "Compress PDF",         _op_compress),
    ("6",  "Add Watermark",        _op_watermark),
    ("7",  "Encrypt PDF",          _op_encrypt),
    ("8",  "Decrypt PDF",          _op_decrypt),
    ("9",  "Rotate Pages",         _op_rotate),
    ("10", "Crop Pages",           _op_crop),
    ("11", "Show PDF Info",        _op_info),
    ("12", "Edit Metadata",        _op_meta),
    ("13", "Extract Text",         _op_extract_text),
    ("14", "Extract Images",       _op_extract_images),
    ("15", "Batch Process",        _op_batch),
    ("0",  "Exit",                 None),
]


def _show_menu() -> None:
    """Display the main menu."""
    console.print("  [bold cyan]Available Operations:[/bold cyan]\n")
    for num, label, _ in _MENU_ITEMS:
        console.print(f"    [bold yellow]{num:>2}.[/bold yellow]  {label}")
    console.print()


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------


def run_tui() -> None:
    """Run the interactive TUI main loop.

    This is the primary entry point for the TUI. It displays the main
    menu, accepts user input, dispatches to the appropriate operation
    handler, and loops until the user chooses to exit.
    """
    while True:
        _clear_screen()
        _show_banner()
        _show_menu()

        choice = _prompt("Select an operation (0 to exit)")
        if not choice:
            continue

        if choice in ("0", "q", "Q", "quit", "exit"):
            console.print("\n  [bold cyan]Goodbye![/bold cyan]\n")
            break

        # Find the matching menu item.
        handler = None
        for num, label, func in _MENU_ITEMS:
            if choice == num:
                handler = func
                break

        if handler is None:
            console.print(f"\n  [red]Invalid choice: {choice}[/red]")
            _wait_continue()
            continue

        try:
            handler()
        except PDFCraftError as exc:
            _show_error("Operation failed", str(exc))
        except Exception as exc:
            _show_error("Unexpected error", f"{type(exc).__name__}: {exc}")

        _wait_continue()
