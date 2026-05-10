"""
PDFCraft Batch Processor - Parallel processing for multiple PDF files.

This module provides the BatchProcessor class, which enables efficient
batch operations on multiple PDF files with parallel processing,
progress tracking, and comprehensive error reporting.

Typical usage:
    >>> from pdfcraft import BatchProcessor
    >>> bp = BatchProcessor(max_workers=4)
    >>> results = bp.process(
    ...     file_list=["a.pdf", "b.pdf", "c.pdf"],
    ...     operation="compress",
    ...     output_dir="./compressed",
    ... )
"""

import os
from pathlib import Path
from typing import (
    Optional, Union, List, Dict, Callable, Any,
)
from dataclasses import dataclass, field
from concurrent.futures import (
    ThreadPoolExecutor,
    as_completed,
    Future,
)
import threading

from pdfcraft.core.engine import PDFEngine
from pdfcraft.exceptions import PDFCraftError
from pdfcraft.utils.helpers import validate_pdf, generate_output_path
from pdfcraft.utils.logger import get_logger


@dataclass
class BatchResult:
    """Result of a single batch operation.

    Attributes:
        input_file: Path to the input file.
        output_file: Path to the output file (if successful).
        success: Whether the operation succeeded.
        error: Error message if the operation failed.
        elapsed: Elapsed time in seconds.
    """

    input_file: str
    output_file: Optional[str] = None
    success: bool = True
    error: Optional[str] = None
    elapsed: float = 0.0


@dataclass
class BatchReport:
    """Summary report for a batch operation.

    Attributes:
        total: Total number of files processed.
        succeeded: Number of successful operations.
        failed: Number of failed operations.
        results: Detailed results for each file.
        errors: Collected error messages.
    """

    total: int = 0
    succeeded: int = 0
    failed: int = 0
    results: List[BatchResult] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    @property
    def success_rate(self) -> float:
        """Return the success rate as a float between 0.0 and 1.0."""
        if self.total == 0:
            return 0.0
        return self.succeeded / self.total

    def summary(self) -> str:
        """Return a human-readable summary string."""
        lines = [
            f"Batch Report: {self.succeeded}/{self.total} succeeded "
            f"({self.success_rate:.1%})",
        ]
        if self.errors:
            lines.append(f"  Errors ({self.failed}):")
            for err in self.errors:
                lines.append(f"    - {err}")
        return "\n".join(lines)


# Type alias for batch progress callback.
BatchProgressCallback = Callable[[int, int, str, str], None]


class BatchProcessor:
    """Batch processor for PDF operations.

    This class enables parallel processing of multiple PDF files with
    configurable worker count, progress tracking, and error collection.

    Supported operations:
        - ``"compress"``: Compress PDF files.
        - ``"encrypt"``: Encrypt PDF files (requires ``password`` kwarg).
        - ``"decrypt"``: Decrypt PDF files (requires ``password`` kwarg).
        - ``"extract_text"``: Extract text from PDF files.
        - ``"get_info"``: Get metadata from PDF files.
        - ``"rotate"``: Rotate pages (requires ``rotation`` kwarg).
        - ``"watermark"``: Add watermark (requires ``text`` or
          ``image_path`` kwargs).

    Attributes:
        max_workers: Maximum number of parallel workers.
        engine: The underlying PDFEngine instance.
        logger: Logger instance.
    """

    SUPPORTED_OPERATIONS = {
        "compress",
        "encrypt",
        "decrypt",
        "extract_text",
        "get_info",
        "rotate",
        "watermark",
    }

    def __init__(
        self,
        max_workers: int = 4,
        engine: Optional[PDFEngine] = None,
    ) -> None:
        """Initialize the BatchProcessor.

        Args:
            max_workers: Maximum number of parallel worker threads.
                Defaults to 4.
            engine: Optional PDFEngine instance.  If ``None``, a new
                instance is created.
        """
        if max_workers < 1:
            raise ValueError("max_workers must be at least 1")

        self.max_workers = max_workers
        self.engine = engine or PDFEngine()
        self.logger = get_logger(__name__)
        self._lock = threading.Lock()

    def process(
        self,
        file_list: List[Union[str, Path]],
        operation: str,
        output_dir: Optional[Union[str, Path]] = None,
        progress: Optional[BatchProgressCallback] = None,
        **kwargs: Any,
    ) -> BatchReport:
        """Process multiple PDF files with the specified operation.

        Args:
            file_list: List of PDF file paths to process.
            operation: Name of the operation to perform. Must be one of
                the supported operations.
            output_dir: Directory for output files.  Required for most
                operations.
            progress: Optional callback ``(
                completed, total, filename, status
            )``.
            **kwargs: Additional keyword arguments passed to the
                underlying PDFEngine method.

        Returns:
            A BatchReport with detailed results.

        Raises:
            ValueError: If *operation* is not supported or *file_list*
                is empty.
        """
        if not file_list:
            raise ValueError("file_list must not be empty")

        operation = operation.lower()
        if operation not in self.SUPPORTED_OPERATIONS:
            raise ValueError(
                f"Unsupported operation '{operation}'. "
                f"Supported: {sorted(self.SUPPORTED_OPERATIONS)}"
            )

        report = BatchReport(total=len(file_list))
        output_dir = Path(output_dir) if output_dir else None

        if output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)

        completed_count = 0

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures: Dict[Future, str] = {}
            for fp in file_list:
                fp_str = str(fp)
                future = executor.submit(
                    self._process_single,
                    fp_str,
                    operation,
                    output_dir,
                    **kwargs,
                )
                futures[future] = fp_str

            for future in as_completed(futures):
                fp_str = futures[future]
                try:
                    result = future.result()
                except Exception as exc:
                    result = BatchResult(
                        input_file=fp_str,
                        success=False,
                        error=str(exc),
                    )

                with self._lock:
                    report.results.append(result)
                    if result.success:
                        report.succeeded += 1
                    else:
                        report.failed += 1
                        report.errors.append(
                            f"{fp_str}: {result.error}"
                        )
                    completed_count += 1

                if progress is not None:
                    status = "OK" if result.success else "FAIL"
                    try:
                        progress(
                            completed_count,
                            len(file_list),
                            os.path.basename(fp_str),
                            status,
                        )
                    except Exception:
                        pass

        self.logger.info(report.summary())
        return report

    def _process_single(
        self,
        input_file: str,
        operation: str,
        output_dir: Optional[Path],
        **kwargs: Any,
    ) -> BatchResult:
        """Process a single file with the given operation.

        This method runs inside a worker thread.

        Args:
            input_file: Path to the input PDF.
            operation: Operation name.
            output_dir: Output directory (may be ``None``).
            **kwargs: Additional arguments for the operation.

        Returns:
            A BatchResult for this file.
        """
        import time
        start = time.monotonic()

        try:
            validate_pdf(input_file)
        except PDFCraftError as exc:
            return BatchResult(
                input_file=input_file,
                success=False,
                error=str(exc),
            )

        output_path: Optional[str] = None
        engine = self.engine

        try:
            if operation == "compress":
                quality = kwargs.get("quality", 0.7)
                out = generate_output_path(
                    input_file, "_compressed", output_dir
                )
                output_path = engine.compress_pdf(
                    input_file, out, quality=quality
                )

            elif operation == "encrypt":
                password = kwargs.get("password", "")
                if not password:
                    return BatchResult(
                        input_file=input_file,
                        success=False,
                        error="Password is required for encryption",
                    )
                out = generate_output_path(
                    input_file, "_encrypted", output_dir
                )
                output_path = engine.encrypt_pdf(
                    input_file, out, password=password
                )

            elif operation == "decrypt":
                password = kwargs.get("password", "")
                if not password:
                    return BatchResult(
                        input_file=input_file,
                        success=False,
                        error="Password is required for decryption",
                    )
                out = generate_output_path(
                    input_file, "_decrypted", output_dir
                )
                output_path = engine.decrypt_pdf(
                    input_file, out, password=password
                )

            elif operation == "extract_text":
                out = generate_output_path(
                    input_file, "", output_dir, ext=".txt"
                )
                engine.extract_text(input_file, output_path=out)
                output_path = out

            elif operation == "get_info":
                # get_info does not produce an output file.
                info = engine.get_info(input_file)
                self.logger.debug(
                    "Info for %s: %s", input_file, info
                )
                output_path = None

            elif operation == "rotate":
                rotation = kwargs.get("rotation", 90)
                pages = kwargs.get("pages", None)
                out = generate_output_path(
                    input_file, "_rotated", output_dir
                )
                output_path = engine.rotate_pages(
                    input_file, out, rotation=rotation, pages=pages
                )

            elif operation == "watermark":
                text = kwargs.get("text", "")
                image_path = kwargs.get("image_path", None)
                opacity = kwargs.get("opacity", 0.3)
                position = kwargs.get("position", "center")
                out = generate_output_path(
                    input_file, "_watermarked", output_dir
                )
                output_path = engine.add_watermark(
                    input_file,
                    out,
                    text=text,
                    image_path=image_path,
                    opacity=opacity,
                    position=position,
                )

            else:
                return BatchResult(
                    input_file=input_file,
                    success=False,
                    error=f"Unknown operation: {operation}",
                )

            elapsed = time.monotonic() - start
            return BatchResult(
                input_file=input_file,
                output_file=output_path,
                success=True,
                elapsed=elapsed,
            )

        except PDFCraftError as exc:
            elapsed = time.monotonic() - start
            return BatchResult(
                input_file=input_file,
                success=False,
                error=str(exc),
                elapsed=elapsed,
            )
        except Exception as exc:
            elapsed = time.monotonic() - start
            return BatchResult(
                input_file=input_file,
                success=False,
                error=f"Unexpected error: {exc}",
                elapsed=elapsed,
            )

    def compress_batch(
        self,
        file_list: List[Union[str, Path]],
        output_dir: Union[str, Path],
        quality: float = 0.7,
        progress: Optional[BatchProgressCallback] = None,
    ) -> BatchReport:
        """Convenience method to compress multiple PDFs.

        Args:
            file_list: List of PDF file paths.
            output_dir: Directory for compressed output files.
            quality: Compression quality (0.0 - 1.0).
            progress: Optional progress callback.

        Returns:
            BatchReport with detailed results.
        """
        return self.process(
            file_list,
            "compress",
            output_dir=output_dir,
            quality=quality,
            progress=progress,
        )

    def encrypt_batch(
        self,
        file_list: List[Union[str, Path]],
        output_dir: Union[str, Path],
        password: str,
        progress: Optional[BatchProgressCallback] = None,
    ) -> BatchReport:
        """Convenience method to encrypt multiple PDFs.

        Args:
            file_list: List of PDF file paths.
            output_dir: Directory for encrypted output files.
            password: Password for encryption.
            progress: Optional progress callback.

        Returns:
            BatchReport with detailed results.
        """
        return self.process(
            file_list,
            "encrypt",
            output_dir=output_dir,
            password=password,
            progress=progress,
        )

    def extract_text_batch(
        self,
        file_list: List[Union[str, Path]],
        output_dir: Union[str, Path],
        progress: Optional[BatchProgressCallback] = None,
    ) -> BatchReport:
        """Convenience method to extract text from multiple PDFs.

        Args:
            file_list: List of PDF file paths.
            output_dir: Directory for text output files.
            progress: Optional progress callback.

        Returns:
            BatchReport with detailed results.
        """
        return self.process(
            file_list,
            "extract_text",
            output_dir=output_dir,
            progress=progress,
        )
