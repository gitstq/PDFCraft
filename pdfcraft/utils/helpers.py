"""
PDFCraft Helper Utilities - Common helper functions.

This module provides utility functions used throughout PDFCraft,
including file validation, path generation, page range parsing,
and file size formatting.
"""

import os
from pathlib import Path
from typing import List, Optional, Tuple, Union

from pdfcraft.exceptions import PDFCraftError


def validate_pdf(path: Union[str, Path]) -> Path:
    """Validate that a file exists and appears to be a valid PDF.

    This function checks:
    1. The file exists.
    2. The file is not empty.
    3. The file extension is ``.pdf`` (case-insensitive).
    4. The file starts with the PDF magic bytes (``%PDF-``).

    Args:
        path: Path to the file to validate.

    Returns:
        The resolved Path object if validation passes.

    Raises:
        PDFCraftError: If validation fails for any reason.
    """
    path = Path(path).resolve()

    if not path.exists():
        raise PDFCraftError(f"File does not exist: {path}")

    if not path.is_file():
        raise PDFCraftError(f"Path is not a file: {path}")

    if path.stat().st_size == 0:
        raise PDFCraftError(f"File is empty: {path}")

    if path.suffix.lower() != ".pdf":
        raise PDFCraftError(
            f"File does not have a .pdf extension: {path}"
        )

    # Check PDF magic bytes.
    try:
        with open(path, "rb") as f:
            header = f.read(5)
            if header != b"%PDF-":
                raise PDFCraftError(
                    f"File does not appear to be a valid PDF: {path}"
                )
    except OSError as exc:
        raise PDFCraftError(
            f"Cannot read file for validation: {path}"
        ) from exc

    return path


def get_file_size(path: Union[str, Path]) -> str:
    """Get the size of a file as a human-readable string.

    Args:
        path: Path to the file.

    Returns:
        Human-readable file size string, e.g. ``"2.45 MB"``.

    Raises:
        PDFCraftError: If the file does not exist.
    """
    path = Path(path)
    if not path.exists():
        raise PDFCraftError(f"File does not exist: {path}")

    size_bytes = path.stat().st_size
    return format_file_size(size_bytes)


def format_file_size(size_bytes: int) -> str:
    """Format a byte count into a human-readable string.

    The function uses binary prefixes (KiB, MiB, GiB, TiB) for
    sizes >= 1024 bytes.

    Args:
        size_bytes: Size in bytes.

    Returns:
        Formatted string, e.g. ``"1.50 MiB"`` or ``"256 B"``.
    """
    if size_bytes < 0:
        return "0 B"

    units = ["B", "KiB", "MiB", "GiB", "TiB"]
    unit_index = 0
    size = float(size_bytes)

    while size >= 1024.0 and unit_index < len(units) - 1:
        size /= 1024.0
        unit_index += 1

    if unit_index == 0:
        return f"{int(size)} B"

    return f"{size:.2f} {units[unit_index]}"


def generate_output_path(
    input_path: Union[str, Path],
    suffix: str,
    output_dir: Optional[Union[str, Path]] = None,
    ext: Optional[str] = None,
) -> str:
    """Generate an output file path based on an input file path.

    The output filename is derived from the input filename with an
    optional suffix inserted before the extension.  If *output_dir* is
    provided, the file is placed in that directory; otherwise, it is
    placed alongside the input file.

    Args:
        input_path: Path to the input file.
        suffix: Suffix to append to the stem (before the extension).
            Use an empty string for no suffix.
        output_dir: Optional output directory.  If ``None``, the
            output is placed in the same directory as the input.
        ext: Optional file extension override (e.g. ``".txt"``).
            If ``None``, the original extension is preserved.

    Returns:
        Absolute path to the generated output file as a string.

    Example:
        >>> generate_output_path("doc.pdf", "_compressed", "./out")
        '/abs/path/out/doc_compressed.pdf'
        >>> generate_output_path("doc.pdf", "", ext=".txt")
        '/abs/path/doc.txt'
    """
    input_path = Path(input_path)
    stem = input_path.stem + suffix

    if ext is None:
        ext = input_path.suffix

    filename = stem + ext

    if output_dir is not None:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        return str((output_dir / filename).resolve())

    return str((input_path.parent / filename).resolve())


def parse_page_ranges(
    range_str: str,
    total_pages: int,
) -> List[Tuple[int, int]]:
    """Parse a page range string into a list of (start, end) tuples.

    The range string uses 1-based page numbers and supports:
    - Single pages: ``"5"``
    - Ranges: ``"1-3"``
    - Mixed: ``"1-3,5,7-10"``
    - Open-ended: ``"5-"`` (from page 5 to the last page)

    All values are converted to 0-based indices in the returned tuples.

    Args:
        range_str: The page range string to parse.
        total_pages: Total number of pages in the document.

    Returns:
        List of ``(start, end)`` tuples using 0-based indices,
        where both *start* and *end* are inclusive.

    Raises:
        PDFCraftError: If the range string is malformed or any page
            number is out of range.

    Examples:
        >>> parse_page_ranges("1-3,5", 10)
        [(0, 2), (4, 4)]
        >>> parse_page_ranges("5-", 10)
        [(4, 9)]
    """
    if not range_str or not range_str.strip():
        raise PDFCraftError("Page range string is empty")

    range_str = range_str.strip()
    result: List[Tuple[int, int]] = []

    for part in range_str.split(","):
        part = part.strip()
        if not part:
            continue

        if "-" in part:
            segments = part.split("-", 1)
            start_str = segments[0].strip()
            end_str = segments[1].strip()

            if not start_str:
                raise PDFCraftError(
                    f"Invalid range '{part}': missing start page"
                )

            try:
                start = int(start_str)
            except ValueError:
                raise PDFCraftError(
                    f"Invalid range '{part}': "
                    f"'{start_str}' is not a valid integer"
                )

            if start < 1 or start > total_pages:
                raise PDFCraftError(
                    f"Page {start} is out of range "
                    f"(1-{total_pages})"
                )

            if not end_str:
                # Open-ended range: from start to last page.
                end = total_pages
            else:
                try:
                    end = int(end_str)
                except ValueError:
                    raise PDFCraftError(
                        f"Invalid range '{part}': "
                        f"'{end_str}' is not a valid integer"
                    )

                if end < 1 or end > total_pages:
                    raise PDFCraftError(
                        f"Page {end} is out of range "
                        f"(1-{total_pages})"
                    )

            if start > end:
                raise PDFCraftError(
                    f"Invalid range '{part}': "
                    f"start ({start}) > end ({end})"
                )

            result.append((start - 1, end - 1))
        else:
            # Single page.
            try:
                page = int(part)
            except ValueError:
                raise PDFCraftError(
                    f"Invalid page number '{part}': "
                    f"not a valid integer"
                )

            if page < 1 or page > total_pages:
                raise PDFCraftError(
                    f"Page {page} is out of range "
                    f"(1-{total_pages})"
                )

            result.append((page - 1, page - 1))

    # Sort and merge overlapping ranges.
    result.sort(key=lambda x: x[0])
    merged: List[Tuple[int, int]] = []
    for start, end in result:
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    return merged
