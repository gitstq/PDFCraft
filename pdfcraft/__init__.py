"""
PDFCraft - A lightweight local PDF toolbox.

PDFCraft provides a comprehensive set of tools for PDF manipulation,
including merging, splitting, converting, compressing, watermarking,
encrypting/decrypting, and more.

Dependencies:
    - PyMuPDF (fitz)
    - Pillow (PIL)

Usage:
    >>> from pdfcraft import PDFEngine
    >>> engine = PDFEngine()
    >>> info = engine.get_info("document.pdf")
"""

__version__ = "0.1.0"
__author__ = "PDFCraft Team"
__license__ = "MIT"

from pdfcraft.exceptions import (
    PDFCraftError,
    PDFFileError,
    PDFPasswordError,
    PDFRangeError,
    PDFConversionError,
)
from pdfcraft.core.engine import PDFEngine
from pdfcraft.core.batch import BatchProcessor
from pdfcraft.utils.helpers import (
    validate_pdf,
    get_file_size,
    generate_output_path,
    parse_page_ranges,
    format_file_size,
)
from pdfcraft.utils.logger import setup_logger

__all__ = [
    "PDFEngine",
    "BatchProcessor",
    "PDFCraftError",
    "PDFFileError",
    "PDFPasswordError",
    "PDFRangeError",
    "PDFConversionError",
    "validate_pdf",
    "get_file_size",
    "generate_output_path",
    "parse_page_ranges",
    "format_file_size",
    "setup_logger",
]
