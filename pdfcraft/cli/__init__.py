"""
PDFCraft CLI - Command-line interface for PDFCraft.

This package provides both a Click-based CLI and a simple TUI
(text user interface) for interacting with the PDFCraft engine.

Usage:
    # CLI mode
    pdfcraft merge file1.pdf file2.pdf -o merged.pdf
    pdfcraft split input.pdf -o ./output -r "1-3,5"
    pdfcraft info input.pdf

    # TUI mode
    pdfcraft tui
"""

from pdfcraft.cli.main import cli

__all__ = ["cli"]
