"""
PDFCraft Exceptions - Custom exception classes.

This module defines all custom exceptions used throughout PDFCraft,
kept in a separate module to avoid circular import issues.
"""


class PDFCraftError(Exception):
    """Base exception for all PDFCraft errors."""
    pass


class PDFFileError(PDFCraftError):
    """Raised when a PDF file operation fails."""
    pass


class PDFPasswordError(PDFCraftError):
    """Raised when password-related operations fail."""
    pass


class PDFRangeError(PDFCraftError):
    """Raised when page range specifications are invalid."""
    pass


class PDFConversionError(PDFCraftError):
    """Raised when format conversion fails."""
    pass
