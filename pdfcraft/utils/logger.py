"""
PDFCraft Logger - Logging configuration and management.

This module provides a centralized logging setup for PDFCraft,
including colored console output, optional file logging, and
log level management.

Typical usage:
    >>> from pdfcraft.utils.logger import setup_logger, get_logger
    >>> setup_logger(level="DEBUG", log_file="pdfcraft.log")
    >>> logger = get_logger(__name__)
    >>> logger.info("Processing started")
"""

import logging
import sys
from pathlib import Path
from typing import Optional, Union


# ANSI color codes for console output.
_COLORS = {
    "reset": "\033[0m",
    "bold": "\033[1m",
    "red": "\033[31m",
    "green": "\033[32m",
    "yellow": "\033[33m",
    "blue": "\033[34m",
    "magenta": "\033[35m",
    "cyan": "\033[36m",
    "white": "\033[37m",
    "grey": "\033[90m",
}

# Map log levels to colors.
_LEVEL_COLORS = {
    logging.DEBUG: "cyan",
    logging.INFO: "green",
    logging.WARNING: "yellow",
    logging.ERROR: "red",
    logging.CRITICAL: "bold_red",
}

# Module-level flag to prevent duplicate handler setup.
_initialized = False
_logger_cache: dict = {}


class ColoredFormatter(logging.Formatter):
    """Custom formatter that adds ANSI color codes to log messages.

    The format includes timestamp, logger name, log level, and message.
    Colors are applied based on the log level.

    Attributes:
        use_colors: Whether to apply colors (auto-disabled for
            non-TTY outputs).
        fmt: Format string for log messages.
        datefmt: Format string for timestamps.
    """

    def __init__(
        self,
        fmt: Optional[str] = None,
        datefmt: Optional[str] = None,
        use_colors: bool = True,
    ) -> None:
        """Initialize the ColoredFormatter.

        Args:
            fmt: Log message format string.  If ``None``, a default
                format is used.
            datefmt: Timestamp format string.  If ``None``,
                ``"%Y-%m-%d %H:%M:%S"`` is used.
            use_colors: Whether to apply ANSI colors.  Automatically
                disabled if the output stream is not a TTY.
        """
        if fmt is None:
            fmt = (
                "%(asctime)s | %(name)-20s | "
                "%(levelname)-8s | %(message)s"
            )
        if datefmt is None:
            datefmt = "%Y-%m-%d %H:%M:%S"

        super().__init__(fmt=fmt, datefmt=datefmt)
        self.use_colors = use_colors

        # Auto-detect TTY support.
        if self.use_colors and not sys.stderr.isatty():
            self.use_colors = False

    def format(self, record: logging.LogRecord) -> str:
        """Format a log record with optional color codes.

        Args:
            record: The log record to format.

        Returns:
            The formatted log message string.
        """
        if self.use_colors:
            record.levelname = self._colorize(
                record.levelname, record.levelno
            )
            record.name = self._colorize(record.name, "blue")

        return super().format(record)

    def _colorize(self, text: str, level: int) -> str:
        """Apply color to text based on log level.

        Args:
            text: The text to colorize.
            level: The log level (used to pick a color).

        Returns:
            Colorized text string.
        """
        color_name = _LEVEL_COLORS.get(level, "white")
        if color_name == "bold_red":
            return (
                f"{_COLORS['bold']}{_COLORS['red']}"
                f"{text}{_COLORS['reset']}"
            )
        color = _COLORS.get(color_name, _COLORS["reset"])
        return f"{color}{text}{_COLORS['reset']}"


class PlainFormatter(logging.Formatter):
    """Plain formatter without colors, suitable for file logging.

    Attributes:
        fmt: Format string for log messages.
        datefmt: Format string for timestamps.
    """

    def __init__(
        self,
        fmt: Optional[str] = None,
        datefmt: Optional[str] = None,
    ) -> None:
        """Initialize the PlainFormatter.

        Args:
            fmt: Log message format string.  If ``None``, a default
                format is used.
            datefmt: Timestamp format string.  If ``None``,
                ``"%Y-%m-%d %H:%M:%S"`` is used.
        """
        if fmt is None:
            fmt = (
                "%(asctime)s | %(name)-20s | "
                "%(levelname)-8s | %(message)s"
            )
        if datefmt is None:
            datefmt = "%Y-%m-%d %H:%M:%S"
        super().__init__(fmt=fmt, datefmt=datefmt)


def setup_logger(
    level: Union[str, int] = "INFO",
    log_file: Optional[Union[str, Path]] = None,
    console: bool = True,
    use_colors: bool = True,
    logger_name: str = "pdfcraft",
) -> logging.Logger:
    """Set up and configure the PDFCraft root logger.

    This function should be called once at application startup.  It
    configures both console and optional file handlers for the
    PDFCraft logger hierarchy.

    Args:
        level: Logging level as a string (``"DEBUG"``, ``"INFO"``,
            ``"WARNING"``, ``"ERROR"``, ``"CRITICAL"``) or as an
            integer logging level.  Defaults to ``"INFO"``.
        log_file: Optional path to a log file.  If provided, a file
            handler is added with DEBUG-level logging.
        console: Whether to add a console handler.  Defaults to
            ``True``.
        use_colors: Whether to use colored console output.  Defaults
            to ``True``.
        logger_name: Name for the root logger.  Defaults to
            ``"pdfcraft"``.

    Returns:
        Configured logger instance.

    Example:
        >>> setup_logger(level="DEBUG", log_file="debug.log")
        <Logger pdfcraft (DEBUG)>
    """
    global _initialized

    logger = logging.getLogger(logger_name)

    # Convert string level to int if needed.
    if isinstance(level, str):
        level = level.upper()
        numeric_level = getattr(logging, level, logging.INFO)
    else:
        numeric_level = level

    logger.setLevel(numeric_level)

    # Avoid adding duplicate handlers.
    if _initialized:
        # Update existing handler levels.
        for handler in logger.handlers:
            handler.setLevel(numeric_level)
        return logger

    # Clear any pre-existing handlers (e.g. from basicConfig).
    logger.handlers.clear()
    logger.propagate = False

    # Console handler.
    if console:
        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setLevel(numeric_level)
        console_formatter = ColoredFormatter(use_colors=use_colors)
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)

    # File handler.
    if log_file is not None:
        log_file = Path(log_file)
        log_file.parent.mkdir(parents=True, exist_ok=True)

        file_handler = logging.FileHandler(
            str(log_file), encoding="utf-8"
        )
        file_handler.setLevel(logging.DEBUG)
        file_formatter = PlainFormatter()
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)

    _initialized = True
    return logger


def get_logger(name: str) -> logging.Logger:
    """Get a named logger under the PDFCraft hierarchy.

    This function returns a child logger under the ``pdfcraft``
    namespace.  If the root logger has not been configured yet,
    it is set up with default settings.

    Args:
        name: Logger name, typically ``__name__`` of the calling
            module.

    Returns:
        A logging.Logger instance.

    Example:
        >>> logger = get_logger(__name__)
        >>> logger.info("Hello from PDFCraft")
    """
    global _initialized

    if not _initialized:
        setup_logger()

    # Ensure the name is under the pdfcraft namespace.
    if not name.startswith("pdfcraft"):
        full_name = f"pdfcraft.{name}"
    else:
        full_name = name

    if full_name in _logger_cache:
        return _logger_cache[full_name]

    logger = logging.getLogger(full_name)
    _logger_cache[full_name] = logger
    return logger


def set_log_level(level: Union[str, int]) -> None:
    """Change the log level of the PDFCraft root logger.

    Args:
        level: New logging level as a string or integer.

    Example:
        >>> set_log_level("DEBUG")
    """
    logger = logging.getLogger("pdfcraft")
    if isinstance(level, str):
        numeric_level = getattr(logging, level.upper(), logging.INFO)
    else:
        numeric_level = level

    logger.setLevel(numeric_level)
    for handler in logger.handlers:
        handler.setLevel(numeric_level)
