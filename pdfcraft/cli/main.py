"""
PDFCraft CLI - Main entry point.

Provides a comprehensive Click-based command-line interface for all
PDFCraft operations, with rich-formatted output, progress bars, and
graceful error handling.

Usage:
    pdfcraft [OPTIONS] COMMAND [ARGS]...

    pdfcraft merge FILES... [-o OUTPUT] [--bookmarks/--no-bookmarks]
    pdfcraft split INPUT [-o OUTPUT_DIR] [-r RANGES]
    pdfcraft to-images INPUT [-o OUTPUT_DIR] [-d DPI] [--fmt FORMAT]
    pdfcraft to-pdf IMAGES... [-o OUTPUT]
    pdfcraft compress INPUT [-o OUTPUT] [-q QUALITY]
    pdfcraft watermark INPUT [-o OUTPUT] (-t TEXT | -i IMAGE) [...]
    pdfcraft encrypt INPUT [-o OUTPUT] -p PASSWORD
    pdfcraft decrypt INPUT [-o OUTPUT] -p PASSWORD
    pdfcraft rotate INPUT [-o OUTPUT] [-a ANGLE] [-p PAGES]
    pdfcraft crop INPUT [-o OUTPUT] [-m MARGIN]
    pdfcraft info INPUT
    pdfcraft meta INPUT [-o OUTPUT] [--title TITLE] [...]
    pdfcraft extract-text INPUT [-o OUTPUT] [-p PAGES]
    pdfcraft extract-images INPUT [-o OUTPUT_DIR]
    pdfcraft batch COMMAND [FILES...] [-o OUTPUT_DIR] [-j WORKERS]
"""

import os
import sys
import time
from pathlib import Path
from typing import List, Optional

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn
from rich.text import Text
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
# Helpers
# ---------------------------------------------------------------------------


def _verbose_echo(msg: str, verbose: bool) -> None:
    """Print a message only when verbose mode is on."""
    if verbose:
        console.print(f"[dim cyan][VERBOSE] {msg}[/dim cyan]")


def _show_error(title: str, detail: str) -> None:
    """Display a user-friendly error panel."""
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
    console.print()


def _show_size_comparison(
    original_path: str, result_path: str
) -> None:
    """Show a before/after file size comparison table."""
    orig_size = get_file_size(original_path)
    result_size = get_file_size(result_path)

    # Compute raw bytes for ratio.
    orig_bytes = Path(original_path).stat().st_size
    result_bytes = Path(result_path).stat().st_size
    if orig_bytes > 0:
        ratio = result_bytes / orig_bytes * 100
    else:
        ratio = 100.0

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


def _parse_pages(pages_str: Optional[str]) -> Optional[List[int]]:
    """Parse a comma-separated page string into a list of ints.

    Supports formats like ``"1,3,5"`` or ``"1-3,5,7-10"``.
    Returns a flat list of 1-based page numbers, or None if not provided.
    """
    if not pages_str:
        return None
    pages: List[int] = []
    for part in pages_str.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            segs = part.split("-", 1)
            start = int(segs[0].strip())
            end = int(segs[1].strip()) if segs[1].strip() else start
            pages.extend(range(start, end + 1))
        else:
            pages.append(int(part))
    return pages


def _make_progress() -> Progress:
    """Create a Rich Progress instance with a consistent style."""
    return Progress(
        SpinnerColumn(spinner_name="dots"),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(bar_width=40),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        console=console,
    )


# ---------------------------------------------------------------------------
# Shared options
# ---------------------------------------------------------------------------

verbose_option = click.option(
    "-v", "--verbose", is_flag=True, default=False,
    help="Enable verbose output.",
)


def _add_verbose(func):
    """Decorator that adds the verbose flag to a command."""
    return verbose_option(func)


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------


@click.group(
    context_settings={"help_option_names": ["-h", "--help"]},
    invoke_without_command=True,
)
@click.version_option(
    package_name="pdfcraft",
    message="%(prog)s, version %(version)s",
)
@click.pass_context
def cli(ctx: click.Context) -> None:
    """PDFCraft - A lightweight local PDF toolbox.

    Provides merging, splitting, conversion, compression, watermarking,
    encryption, rotation, cropping, metadata editing, and content
    extraction for PDF files.
    """
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


# ---------------------------------------------------------------------------
# merge
# ---------------------------------------------------------------------------


@cli.command(name="merge", help="Merge multiple PDF files into one.")
@click.argument("files", nargs=-1, required=True, type=click.Path(exists=True))
@click.option(
    "-o", "--output", "output_path",
    default=None,
    help="Output file path. Default: <first_file>_merged.pdf",
)
@click.option(
    "--bookmarks/--no-bookmarks", default=True,
    help="Create bookmarks from source filenames. Default: enabled.",
)
@_add_verbose
def merge_cmd(
    files: tuple,
    output_path: Optional[str],
    bookmarks: bool,
    verbose: bool,
) -> None:
    """Merge multiple PDF files into a single document.

    \b
    Examples:
        pdfcraft merge a.pdf b.pdf c.pdf -o merged.pdf
        pdfcraft merge *.pdf --no-bookmarks
    """
    if not files:
        _show_error("No files", "Please provide at least two PDF files to merge.")
        sys.exit(1)

    if output_path is None:
        output_path = generate_output_path(
            files[0], "_merged", ext=".pdf"
        )

    _verbose_echo(f"Merging {len(files)} files into {output_path}", verbose)

    progress = _make_progress()
    with progress:
        task = progress.add_task("Merging PDFs...", total=len(files))

        def _on_progress(current, total, message):
            progress.update(task, completed=current, description=message)

        try:
            engine.merge_pdfs(
                list(files), output_path,
                bookmarks=bookmarks,
                progress=_on_progress,
            )
        except (PDFFileError, ValueError) as exc:
            _show_error("Merge failed", str(exc))
            sys.exit(1)

    _show_success(
        "Merge complete",
        f"Merged {len(files)} files\nOutput: {output_path}",
    )


# ---------------------------------------------------------------------------
# split
# ---------------------------------------------------------------------------


@cli.command(name="split", help="Split a PDF into multiple documents.")
@click.argument("input", type=click.Path(exists=True))
@click.option(
    "-o", "--output-dir", "output_dir",
    default=None,
    help="Output directory. Default: <input>_split/",
)
@click.option(
    "-r", "--ranges", "ranges",
    default=None,
    help='Page ranges, e.g. "1-3,5,7-10". Default: one file per page.',
)
@_add_verbose
def split_cmd(
    input: str,
    output_dir: Optional[str],
    ranges: Optional[str],
    verbose: bool,
) -> None:
    """Split a PDF into multiple documents.

    \b
    Examples:
        pdfcraft split document.pdf -o ./split_output
        pdfcraft split document.pdf -r "1-3,5,7-10" -o ./parts
    """
    if output_dir is None:
        output_dir = generate_output_path(input, "_split", ext="")
        # Remove the .pdf extension from the directory name.
        output_dir = str(Path(output_dir).with_suffix(""))

    _verbose_echo(
        f"Splitting {input} -> {output_dir} (ranges={ranges})",
        verbose,
    )

    progress = _make_progress()
    with progress:
        task = progress.add_task("Splitting PDF...", total=100)

        def _on_progress(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            result_paths = engine.split_pdf(
                input, output_dir,
                ranges=ranges,
                progress=_on_progress,
            )
        except (PDFFileError, PDFRangeError) as exc:
            _show_error("Split failed", str(exc))
            sys.exit(1)

    _show_success(
        "Split complete",
        f"Created {len(result_paths)} files\nOutput dir: {output_dir}",
    )


# ---------------------------------------------------------------------------
# to-images
# ---------------------------------------------------------------------------


@cli.command(name="to-images", help="Convert PDF pages to images.")
@click.argument("input", type=click.Path(exists=True))
@click.option(
    "-o", "--output-dir", "output_dir",
    default=None,
    help="Output directory. Default: <input>_images/",
)
@click.option(
    "-d", "--dpi", "dpi",
    default=150, type=int,
    help="Resolution in DPI. Default: 150.",
)
@click.option(
    "--fmt", "fmt",
    default="png",
    type=click.Choice(["png", "jpeg", "ppm"], case_sensitive=False),
    help="Output image format. Default: png.",
)
@_add_verbose
def to_images_cmd(
    input: str,
    output_dir: Optional[str],
    dpi: int,
    fmt: str,
    verbose: bool,
) -> None:
    """Convert PDF pages to images.

    \b
    Examples:
        pdfcraft to-images document.pdf -o ./images -d 300 --fmt jpeg
        pdfcraft to-images slides.pdf --dpi 200
    """
    if output_dir is None:
        output_dir = generate_output_path(input, "_images", ext="")
        output_dir = str(Path(output_dir).with_suffix(""))

    _verbose_echo(
        f"Converting {input} to {fmt.upper()} (DPI={dpi}) -> {output_dir}",
        verbose,
    )

    progress = _make_progress()
    with progress:
        task = progress.add_task("Converting pages...", total=100)

        def _on_progress(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            result_paths = engine.pdf_to_images(
                input, output_dir,
                dpi=dpi,
                fmt=fmt,
                progress=_on_progress,
            )
        except (PDFFileError, PDFConversionError, ValueError) as exc:
            _show_error("Conversion failed", str(exc))
            sys.exit(1)

    _show_success(
        "Conversion complete",
        f"Converted {len(result_paths)} pages to {fmt.upper()}\n"
        f"Output dir: {output_dir}",
    )


# ---------------------------------------------------------------------------
# to-pdf
# ---------------------------------------------------------------------------


@cli.command(name="to-pdf", help="Convert images into a single PDF.")
@click.argument("images", nargs=-1, required=True, type=click.Path(exists=True))
@click.option(
    "-o", "--output", "output_path",
    default=None,
    help="Output PDF path. Default: <first_image>.pdf",
)
@_add_verbose
def to_pdf_cmd(
    images: tuple,
    output_path: Optional[str],
    verbose: bool,
) -> None:
    """Convert images into a single PDF document.

    \b
    Examples:
        pdfcraft to-pdf img1.png img2.jpg img3.png -o combined.pdf
        pdfcraft to-pdf scan_*.png
    """
    if not images:
        _show_error("No images", "Please provide at least one image file.")
        sys.exit(1)

    if output_path is None:
        output_path = generate_output_path(images[0], "", ext=".pdf")

    _verbose_echo(
        f"Creating PDF from {len(images)} images -> {output_path}",
        verbose,
    )

    progress = _make_progress()
    with progress:
        task = progress.add_task("Creating PDF...", total=len(images))

        def _on_progress(current, total, message):
            progress.update(task, completed=current, description=message)

        try:
            engine.images_to_pdf(
                list(images), output_path,
                progress=_on_progress,
            )
        except (PDFFileError, ValueError) as exc:
            _show_error("Conversion failed", str(exc))
            sys.exit(1)

    _show_success(
        "PDF created",
        f"Combined {len(images)} images into PDF\nOutput: {output_path}",
    )


# ---------------------------------------------------------------------------
# compress
# ---------------------------------------------------------------------------


@cli.command(name="compress", help="Compress a PDF to reduce file size.")
@click.argument("input", type=click.Path(exists=True))
@click.option(
    "-o", "--output", "output_path",
    default=None,
    help="Output file path. Default: <input>_compressed.pdf",
)
@click.option(
    "-q", "--quality", "quality",
    default=0.7, type=float,
    help="Image quality (0.0-1.0). Default: 0.7.",
)
@_add_verbose
def compress_cmd(
    input: str,
    output_path: Optional[str],
    quality: float,
    verbose: bool,
) -> None:
    """Compress a PDF to reduce file size.

    \b
    Examples:
        pdfcraft compress large.pdf -o small.pdf
        pdfcraft compress doc.pdf -q 0.5
    """
    if output_path is None:
        output_path = generate_output_path(input, "_compressed")

    _verbose_echo(
        f"Compressing {input} (quality={quality}) -> {output_path}",
        verbose,
    )

    progress = _make_progress()
    with progress:
        task = progress.add_task("Compressing PDF...", total=100)

        def _on_progress(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            engine.compress_pdf(
                input, output_path,
                quality=quality,
                progress=_on_progress,
            )
        except (PDFFileError, ValueError) as exc:
            _show_error("Compression failed", str(exc))
            sys.exit(1)

    _show_size_comparison(input, output_path)
    _show_success(
        "Compression complete",
        f"Compressed: {input}\nOutput: {output_path}",
    )


# ---------------------------------------------------------------------------
# watermark
# ---------------------------------------------------------------------------


@cli.command(name="watermark", help="Add text or image watermark to a PDF.")
@click.argument("input", type=click.Path(exists=True))
@click.option(
    "-o", "--output", "output_path",
    default=None,
    help="Output file path. Default: <input>_watermarked.pdf",
)
@click.option(
    "-t", "--text", "text",
    default=None,
    help="Watermark text.",
)
@click.option(
    "-i", "--image", "image_path",
    default=None,
    type=click.Path(exists=True),
    help="Watermark image file.",
)
@click.option(
    "--opacity", "opacity",
    default=0.3, type=float,
    help="Opacity (0.0-1.0). Default: 0.3.",
)
@click.option(
    "--position", "position",
    default="center",
    type=click.Choice([
        "center", "top-left", "top-right",
        "bottom-left", "bottom-right", "tile",
    ], case_sensitive=False),
    help="Watermark position. Default: center.",
)
@_add_verbose
def watermark_cmd(
    input: str,
    output_path: Optional[str],
    text: Optional[str],
    image_path: Optional[str],
    opacity: float,
    position: str,
    verbose: bool,
) -> None:
    """Add a text or image watermark to every page of a PDF.

    Provide either -t TEXT or -i IMAGE (or both; image takes precedence).

    \b
    Examples:
        pdfcraft watermark doc.pdf -t "CONFIDENTIAL" --opacity 0.2
        pdfcraft watermark doc.pdf -i logo.png --position bottom-right
        pdfcraft watermark doc.pdf -t "DRAFT" --position tile --opacity 0.1
    """
    if not text and not image_path:
        _show_error(
            "Missing watermark",
            "Please provide either -t TEXT or -i IMAGE.",
        )
        sys.exit(1)

    if output_path is None:
        output_path = generate_output_path(input, "_watermarked")

    wm_type = "image" if image_path else "text"
    _verbose_echo(
        f"Adding {wm_type} watermark to {input} (opacity={opacity}, "
        f"position={position}) -> {output_path}",
        verbose,
    )

    progress = _make_progress()
    with progress:
        task = progress.add_task("Watermarking PDF...", total=100)

        def _on_progress(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            engine.add_watermark(
                input, output_path,
                text=text or "",
                image_path=image_path,
                opacity=opacity,
                position=position,
                progress=_on_progress,
            )
        except (PDFFileError, ValueError) as exc:
            _show_error("Watermark failed", str(exc))
            sys.exit(1)

    _show_success(
        "Watermark applied",
        f"Added {wm_type} watermark\nOutput: {output_path}",
    )


# ---------------------------------------------------------------------------
# encrypt
# ---------------------------------------------------------------------------


@cli.command(name="encrypt", help="Encrypt a PDF with a password.")
@click.argument("input", type=click.Path(exists=True))
@click.option(
    "-o", "--output", "output_path",
    default=None,
    help="Output file path. Default: <input>_encrypted.pdf",
)
@click.option(
    "-p", "--password", "password",
    required=True, prompt=True, hide_input=True,
    help="Password to encrypt the PDF.",
)
@_add_verbose
def encrypt_cmd(
    input: str,
    output_path: Optional[str],
    password: str,
    verbose: bool,
) -> None:
    """Encrypt a PDF with AES-256 encryption.

    \b
    Examples:
        pdfcraft encrypt doc.pdf -p mypassword
        pdfcraft encrypt doc.pdf -p secret -o doc_encrypted.pdf
    """
    if output_path is None:
        output_path = generate_output_path(input, "_encrypted")

    _verbose_echo(f"Encrypting {input} -> {output_path}", verbose)

    progress = _make_progress()
    with progress:
        task = progress.add_task("Encrypting PDF...", total=1)

        def _on_progress(current, total, message):
            progress.update(task, completed=current, description=message)

        try:
            engine.encrypt_pdf(
                input, output_path,
                password=password,
                progress=_on_progress,
            )
        except (PDFPasswordError, PDFFileError) as exc:
            _show_error("Encryption failed", str(exc))
            sys.exit(1)

    _show_success(
        "Encryption complete",
        f"PDF encrypted with AES-256\nOutput: {output_path}",
    )


# ---------------------------------------------------------------------------
# decrypt
# ---------------------------------------------------------------------------


@cli.command(name="decrypt", help="Decrypt a password-protected PDF.")
@click.argument("input", type=click.Path(exists=True))
@click.option(
    "-o", "--output", "output_path",
    default=None,
    help="Output file path. Default: <input>_decrypted.pdf",
)
@click.option(
    "-p", "--password", "password",
    required=True, prompt=True, hide_input=True,
    help="Password to decrypt the PDF.",
)
@_add_verbose
def decrypt_cmd(
    input: str,
    output_path: Optional[str],
    password: str,
    verbose: bool,
) -> None:
    """Decrypt a password-protected PDF.

    \b
    Examples:
        pdfcraft decrypt encrypted.pdf -p mypassword
        pdfcraft decrypt locked.pdf -p secret -o unlocked.pdf
    """
    if output_path is None:
        output_path = generate_output_path(input, "_decrypted")

    _verbose_echo(f"Decrypting {input} -> {output_path}", verbose)

    progress = _make_progress()
    with progress:
        task = progress.add_task("Decrypting PDF...", total=1)

        def _on_progress(current, total, message):
            progress.update(task, completed=current, description=message)

        try:
            engine.decrypt_pdf(
                input, output_path,
                password=password,
                progress=_on_progress,
            )
        except (PDFPasswordError, PDFFileError) as exc:
            _show_error("Decryption failed", str(exc))
            sys.exit(1)

    _show_success(
        "Decryption complete",
        f"PDF decrypted successfully\nOutput: {output_path}",
    )


# ---------------------------------------------------------------------------
# rotate
# ---------------------------------------------------------------------------


@cli.command(name="rotate", help="Rotate pages of a PDF.")
@click.argument("input", type=click.Path(exists=True))
@click.option(
    "-o", "--output", "output_path",
    default=None,
    help="Output file path. Default: <input>_rotated.pdf",
)
@click.option(
    "-a", "--angle", "angle",
    default=90, type=int,
    help="Rotation angle in degrees (multiple of 90). Default: 90.",
)
@click.option(
    "-p", "--pages", "pages",
    default=None,
    help='Pages to rotate, e.g. "1,3,5-7". Default: all pages.',
)
@_add_verbose
def rotate_cmd(
    input: str,
    output_path: Optional[str],
    angle: int,
    pages: Optional[str],
    verbose: bool,
) -> None:
    """Rotate pages of a PDF.

    \b
    Examples:
        pdfcraft rotate doc.pdf -a 90
        pdfcraft rotate doc.pdf -a 180 -p "1,3,5"
        pdfcraft rotate doc.pdf -a 270 -p "2-4" -o rotated.pdf
    """
    if output_path is None:
        output_path = generate_output_path(input, "_rotated")

    page_list = _parse_pages(pages)

    _verbose_echo(
        f"Rotating {input} by {angle} degrees "
        f"(pages={pages or 'all'}) -> {output_path}",
        verbose,
    )

    progress = _make_progress()
    with progress:
        task = progress.add_task("Rotating pages...", total=100)

        def _on_progress(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            engine.rotate_pages(
                input, output_path,
                rotation=angle,
                pages=page_list,
                progress=_on_progress,
            )
        except (PDFFileError, PDFRangeError, ValueError) as exc:
            _show_error("Rotation failed", str(exc))
            sys.exit(1)

    _show_success(
        "Rotation complete",
        f"Rotated by {angle} degrees\nOutput: {output_path}",
    )


# ---------------------------------------------------------------------------
# crop
# ---------------------------------------------------------------------------


@cli.command(name="crop", help="Crop pages of a PDF.")
@click.argument("input", type=click.Path(exists=True))
@click.option(
    "-o", "--output", "output_path",
    default=None,
    help="Output file path. Default: <input>_cropped.pdf",
)
@click.option(
    "-m", "--margin", "margin",
    default=36, type=float,
    help="Crop margin in points (1pt = 1/72in). Default: 36.",
)
@click.option(
    "-p", "--pages", "pages",
    default=None,
    help='Pages to crop, e.g. "1,3,5-7". Default: all pages.',
)
@_add_verbose
def crop_cmd(
    input: str,
    output_path: Optional[str],
    margin: float,
    pages: Optional[str],
    verbose: bool,
) -> None:
    """Crop pages of a PDF by reducing page dimensions.

    A positive margin crops inward; a negative margin adds whitespace.

    \b
    Examples:
        pdfcraft crop doc.pdf -m 50
        pdfcraft crop doc.pdf -m 72 -p "1,3" -o cropped.pdf
    """
    if output_path is None:
        output_path = generate_output_path(input, "_cropped")

    page_list = _parse_pages(pages)

    _verbose_echo(
        f"Cropping {input} (margin={margin}pt, "
        f"pages={pages or 'all'}) -> {output_path}",
        verbose,
    )

    progress = _make_progress()
    with progress:
        task = progress.add_task("Cropping pages...", total=100)

        def _on_progress(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            engine.crop_pages(
                input, output_path,
                margin=margin,
                pages=page_list,
                progress=_on_progress,
            )
        except (PDFFileError, PDFRangeError) as exc:
            _show_error("Crop failed", str(exc))
            sys.exit(1)

    _show_success(
        "Crop complete",
        f"Cropped with {margin}pt margin\nOutput: {output_path}",
    )


# ---------------------------------------------------------------------------
# info
# ---------------------------------------------------------------------------


@cli.command(name="info", help="Show PDF metadata and information.")
@click.argument("input", type=click.Path(exists=True))
@_add_verbose
def info_cmd(input: str, verbose: bool) -> None:
    """Display detailed metadata and information about a PDF.

    \b
    Examples:
        pdfcraft info document.pdf
    """
    _verbose_echo(f"Reading info for {input}", verbose)

    try:
        info = engine.get_info(input)
    except PDFFileError as exc:
        _show_error("Info failed", str(exc))
        sys.exit(1)

    table = Table(
        title=f"PDF Information: {Path(input).name}",
        box=box.ROUNDED,
        show_header=False,
        title_style="bold cyan",
        header_style="bold magenta",
    )
    table.add_column("Property", style="bold cyan", width=20)
    table.add_column("Value", style="white")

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
        elif isinstance(value, int):
            value = str(value)
        if not value:
            value = "[dim](empty)[/dim]"
        table.add_row(label, str(value))

    console.print()
    console.print(table)
    console.print()


# ---------------------------------------------------------------------------
# meta
# ---------------------------------------------------------------------------


@cli.command(name="meta", help="Edit PDF metadata.")
@click.argument("input", type=click.Path(exists=True))
@click.option(
    "-o", "--output", "output_path",
    default=None,
    help="Output file path. Default: <input>_meta.pdf",
)
@click.option("--title", "title", default=None, help="Set document title.")
@click.option("--author", "author", default=None, help="Set document author.")
@click.option("--subject", "subject", default=None, help="Set document subject.")
@click.option("--keywords", "keywords", default=None, help="Set document keywords.")
@_add_verbose
def meta_cmd(
    input: str,
    output_path: Optional[str],
    title: Optional[str],
    author: Optional[str],
    subject: Optional[str],
    keywords: Optional[str],
    verbose: bool,
) -> None:
    """Edit PDF metadata fields.

    \b
    Examples:
        pdfcraft meta doc.pdf --title "My Report" --author "John"
        pdfcraft meta doc.pdf --keywords "pdf,report" -o tagged.pdf
    """
    metadata = {}
    if title is not None:
        metadata["title"] = title
    if author is not None:
        metadata["author"] = author
    if subject is not None:
        metadata["subject"] = subject
    if keywords is not None:
        metadata["keywords"] = keywords

    if not metadata:
        _show_error(
            "No metadata specified",
            "Please provide at least one metadata field "
            "(--title, --author, --subject, --keywords).",
        )
        sys.exit(1)

    if output_path is None:
        output_path = generate_output_path(input, "_meta")

    _verbose_echo(
        f"Setting metadata on {input}: {metadata} -> {output_path}",
        verbose,
    )

    progress = _make_progress()
    with progress:
        task = progress.add_task("Updating metadata...", total=1)

        def _on_progress(current, total, message):
            progress.update(task, completed=current, description=message)

        try:
            engine.set_info(
                input, output_path,
                metadata=metadata,
                progress=_on_progress,
            )
        except PDFFileError as exc:
            _show_error("Metadata update failed", str(exc))
            sys.exit(1)

    _show_success(
        "Metadata updated",
        f"Updated fields: {', '.join(metadata.keys())}\n"
        f"Output: {output_path}",
    )


# ---------------------------------------------------------------------------
# extract-text
# ---------------------------------------------------------------------------


@cli.command(name="extract-text", help="Extract text content from a PDF.")
@click.argument("input", type=click.Path(exists=True))
@click.option(
    "-o", "--output", "output_path",
    default=None,
    help="Output text file. Default: print to console.",
)
@click.option(
    "-p", "--pages", "pages",
    default=None,
    help='Pages to extract, e.g. "1,3,5-7". Default: all pages.',
)
@_add_verbose
def extract_text_cmd(
    input: str,
    output_path: Optional[str],
    pages: Optional[str],
    verbose: bool,
) -> None:
    """Extract text content from a PDF.

    \b
    Examples:
        pdfcraft extract-text doc.pdf
        pdfcraft extract-text doc.pdf -o text.txt -p "1-5"
        pdfcraft extract-text doc.pdf -p "1,3,10"
    """
    page_list = _parse_pages(pages)

    _verbose_echo(
        f"Extracting text from {input} (pages={pages or 'all'})",
        verbose,
    )

    progress = _make_progress()
    with progress:
        task = progress.add_task("Extracting text...", total=100)

        def _on_progress(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            text = engine.extract_text(
                input,
                output_path=output_path,
                pages=page_list,
                progress=_on_progress,
            )
        except (PDFFileError, PDFRangeError) as exc:
            _show_error("Text extraction failed", str(exc))
            sys.exit(1)

    if output_path:
        _show_success(
            "Text extracted",
            f"Text saved to: {output_path}\n"
            f"Total characters: {len(text):,}",
        )
    else:
        console.print()
        console.print(
            Panel(
                Text(text[:3000], style="white"),
                title="[bold cyan]Extracted Text[/bold cyan]",
                border_style="cyan",
                box=box.ROUNDED,
                subtitle=(
                    f"[dim]{len(text):,} characters total"
                    + (" (showing first 3000)" if len(text) > 3000 else "")
                    + "[/dim]"
                ),
            )
        )
        console.print()


# ---------------------------------------------------------------------------
# extract-images
# ---------------------------------------------------------------------------


@cli.command(name="extract-images", help="Extract embedded images from a PDF.")
@click.argument("input", type=click.Path(exists=True))
@click.option(
    "-o", "--output-dir", "output_dir",
    default=None,
    help="Output directory. Default: <input>_extracted_images/",
)
@_add_verbose
def extract_images_cmd(
    input: str,
    output_dir: Optional[str],
    verbose: bool,
) -> None:
    """Extract all embedded images from a PDF.

    \b
    Examples:
        pdfcraft extract-images document.pdf
        pdfcraft extract-images document.pdf -o ./images
    """
    if output_dir is None:
        output_dir = generate_output_path(input, "_extracted_images", ext="")
        output_dir = str(Path(output_dir).with_suffix(""))

    _verbose_echo(
        f"Extracting images from {input} -> {output_dir}",
        verbose,
    )

    progress = _make_progress()
    with progress:
        task = progress.add_task("Extracting images...", total=100)

        def _on_progress(current, total, message):
            if total > 0:
                progress.update(task, completed=int(current / total * 100), description=message)

        try:
            result_paths = engine.extract_images(
                input, output_dir,
                progress=_on_progress,
            )
        except PDFFileError as exc:
            _show_error("Image extraction failed", str(exc))
            sys.exit(1)

    if not result_paths:
        console.print()
        console.print(
            Panel(
                "[yellow]No embedded images found in this PDF.[/yellow]",
                title="[bold]Info[/bold]",
                border_style="yellow",
                box=box.ROUNDED,
            )
        )
        console.print()
    else:
        _show_success(
            "Images extracted",
            f"Extracted {len(result_paths)} images\n"
            f"Output dir: {output_dir}",
        )


# ---------------------------------------------------------------------------
# batch
# ---------------------------------------------------------------------------


@cli.command(
    name="batch",
    help="Batch process multiple PDF files.",
)
@click.argument("command", type=click.Choice([
    "compress", "encrypt", "decrypt",
    "extract-text", "get-info", "rotate", "watermark",
]))
@click.argument("files", nargs=-1, required=True, type=click.Path(exists=True))
@click.option(
    "-o", "--output-dir", "output_dir",
    default=None,
    help="Output directory for results.",
)
@click.option(
    "-j", "--workers", "workers",
    default=4, type=int,
    help="Number of parallel workers. Default: 4.",
)
@click.option(
    "-p", "--password", "password",
    default=None,
    help="Password (required for encrypt/decrypt).",
)
@click.option(
    "-q", "--quality", "quality",
    default=0.7, type=float,
    help="Compression quality (0.0-1.0) for compress. Default: 0.7.",
)
@click.option(
    "-a", "--angle", "angle",
    default=90, type=int,
    help="Rotation angle for rotate. Default: 90.",
)
@click.option(
    "-t", "--text", "text",
    default=None,
    help="Watermark text for watermark command.",
)
@click.option(
    "--opacity", "opacity",
    default=0.3, type=float,
    help="Watermark opacity. Default: 0.3.",
)
@_add_verbose
def batch_cmd(
    command: str,
    files: tuple,
    output_dir: Optional[str],
    workers: int,
    password: Optional[str],
    quality: float,
    angle: int,
    text: Optional[str],
    opacity: float,
    verbose: bool,
) -> None:
    """Batch process multiple PDF files with a single command.

    \b
    Examples:
        pdfcraft batch compress *.pdf -o ./compressed -j 4
        pdfcraft batch encrypt *.pdf -p secret -o ./encrypted
        pdfcraft batch extract-text *.pdf -o ./texts
        pdfcraft batch rotate *.pdf -a 90 -o ./rotated -j 2
    """
    if not files:
        _show_error("No files", "Please provide at least one PDF file.")
        sys.exit(1)

    if output_dir is None:
        output_dir = generate_output_path(files[0], "_batch_output", ext="")
        output_dir = str(Path(output_dir).with_suffix(""))

    _verbose_echo(
        f"Batch {command} on {len(files)} files "
        f"(workers={workers}, output={output_dir})",
        verbose,
    )

    # Build kwargs for the batch processor.
    kwargs: dict = {}
    if command == "compress":
        kwargs["quality"] = quality
    elif command in ("encrypt", "decrypt"):
        if not password:
            _show_error(
                "Missing password",
                f"Password is required for '{command}'. Use -p PASSWORD.",
            )
            sys.exit(1)
        kwargs["password"] = password
    elif command == "rotate":
        kwargs["rotation"] = angle
    elif command == "watermark":
        if not text:
            _show_error(
                "Missing watermark text",
                "Use -t TEXT to specify watermark text.",
            )
            sys.exit(1)
        kwargs["text"] = text
        kwargs["opacity"] = opacity

    bp = BatchProcessor(max_workers=workers)
    progress = _make_progress()

    with progress:
        task = progress.add_task(
            f"Batch {command}...", total=len(files)
        )

        def _on_progress(completed, total, filename, status):
            color = "green" if status == "OK" else "red"
            progress.update(
                task,
                completed=completed,
                description=f"[{status}] {filename}",
            )

        try:
            report = bp.process(
                list(files),
                command,
                output_dir=output_dir,
                progress=_on_progress,
                **kwargs,
            )
        except (ValueError, PDFCraftError) as exc:
            _show_error("Batch failed", str(exc))
            sys.exit(1)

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

    # Summary panel.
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
    console.print()

    if report.failed > 0:
        console.print("[bold red]Errors:[/bold red]")
        for err in report.errors:
            console.print(f"  [red]- {err}[/red]")
        console.print()


# ---------------------------------------------------------------------------
# tui
# ---------------------------------------------------------------------------


@cli.command(name="tui", help="Launch interactive TUI menu.")
def tui_cmd() -> None:
    """Launch the interactive text-based user interface.

    \b
    Examples:
        pdfcraft tui
    """
    try:
        from pdfcraft.cli.tui import run_tui
        run_tui()
    except ImportError as exc:
        _show_error(
            "TUI unavailable",
            f"Missing dependency: {exc}. "
            "Please install prompt_toolkit: pip install prompt_toolkit",
        )
        sys.exit(1)
