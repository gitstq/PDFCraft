"""
PDFCraft Core Engine - Main PDF processing engine.

This module provides the PDFEngine class, which serves as the primary
interface for all PDF operations in PDFCraft. It uses PyMuPDF (fitz)
as the underlying PDF library.

Typical usage:
    >>> from pdfcraft import PDFEngine
    >>> engine = PDFEngine()
    >>> engine.merge_pdfs(["file1.pdf", "file2.pdf"], "merged.pdf")
    >>> engine.split_pdf("merged.pdf", "./output", ranges="1-3,5")
"""

import os
import math
import tempfile
from pathlib import Path
from typing import Optional, Union, List, Dict, Callable, Any, Tuple

import fitz  # PyMuPDF

from pdfcraft.exceptions import (
    PDFCraftError,
    PDFFileError,
    PDFPasswordError,
    PDFRangeError,
    PDFConversionError,
)
from pdfcraft.utils.helpers import (
    validate_pdf,
    generate_output_path,
    parse_page_ranges,
    get_file_size,
)
from pdfcraft.utils.logger import get_logger


# Type alias for progress callback functions.
ProgressCallback = Callable[[int, int, Optional[str]], None]


class PDFEngine:
    """Main PDF processing engine for PDFCraft.

    This class provides a comprehensive API for PDF manipulation,
    including merging, splitting, format conversion, compression,
    watermarking, encryption/decryption, rotation, cropping,
    metadata management, and content extraction.

    All methods accept an optional ``progress`` callback that receives
    ``(current, total, message)`` arguments for progress tracking.

    Attributes:
        logger: Logger instance for this engine.
    """

    def __init__(self) -> None:
        """Initialize the PDFEngine."""
        self.logger = get_logger(__name__)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _open_document(
        self, path: Union[str, Path], password: Optional[str] = None
    ) -> fitz.Document:
        """Open a PDF document with error handling.

        Args:
            path: Path to the PDF file.
            password: Optional password for encrypted PDFs.

        Returns:
            An opened fitz.Document instance.

        Raises:
            PDFFileError: If the file cannot be opened.
            PDFPasswordError: If the password is incorrect.
        """
        path = Path(path)
        if not path.exists():
            raise PDFFileError(f"File not found: {path}")

        try:
            doc = fitz.open(str(path))
        except Exception as exc:
            raise PDFFileError(f"Failed to open PDF: {path}") from exc

        if doc.is_encrypted:
            if password is None:
                raise PDFPasswordError(
                    f"PDF is encrypted and no password was provided: {path}"
                )
            if not doc.authenticate(password):
                doc.close()
                raise PDFPasswordError(
                    f"Incorrect password for encrypted PDF: {path}"
                )

        return doc

    def _ensure_output_dir(self, output_path: Union[str, Path]) -> None:
        """Ensure the parent directory of *output_path* exists."""
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    def _report_progress(
        self,
        current: int,
        total: int,
        message: Optional[str] = None,
        progress: Optional[ProgressCallback] = None,
    ) -> None:
        """Invoke the progress callback if one was provided."""
        if progress is not None:
            try:
                progress(current, total, message)
            except Exception:
                # Progress callbacks must never break the main workflow.
                pass

    # ------------------------------------------------------------------
    # Merge
    # ------------------------------------------------------------------

    def merge_pdfs(
        self,
        file_list: List[Union[str, Path]],
        output_path: Union[str, Path],
        bookmarks: bool = True,
        progress: Optional[ProgressCallback] = None,
    ) -> str:
        """Merge multiple PDF files into a single document.

        Args:
            file_list: List of PDF file paths to merge.
            output_path: Path for the merged output PDF.
            bookmarks: If True, create a bookmark (outline entry) for each
                source file using its filename.
            progress: Optional callback ``(current, total, message)``.

        Returns:
            Absolute path to the merged PDF file.

        Raises:
            PDFFileError: If any input file is invalid.
            ValueError: If *file_list* is empty.
        """
        if not file_list:
            raise ValueError("file_list must not be empty")

        self._ensure_output_dir(output_path)
        output_path = Path(output_path).resolve()

        # Validate all inputs first.
        for fp in file_list:
            validate_pdf(fp)

        merged_doc = fitz.open()
        total = len(file_list)
        toc_entries: list = []

        for idx, fp in enumerate(file_list):
            fp = Path(fp)
            self._report_progress(
                idx, total, f"Merging: {fp.name}", progress
            )
            try:
                src = fitz.open(str(fp))
                start_page = merged_doc.page_count
                merged_doc.insert_pdf(src)
                if bookmarks:
                    # Use set_toc to add bookmarks (compatible with
                    # both old and new PyMuPDF versions).
                    toc_entries.append(
                        [1, fp.stem, start_page + 1]
                    )
                src.close()
            except Exception as exc:
                merged_doc.close()
                raise PDFFileError(
                    f"Failed to merge file '{fp}': {exc}"
                ) from exc

        if bookmarks and toc_entries:
            merged_doc.set_toc(toc_entries)

        try:
            merged_doc.save(str(output_path), garbage=4, deflate=True)
        except Exception as exc:
            raise PDFFileError(
                f"Failed to save merged PDF: {exc}"
            ) from exc
        finally:
            merged_doc.close()

        self._report_progress(total, total, "Merge complete", progress)
        self.logger.info(
            "Merged %d files into %s", total, output_path
        )
        return str(output_path)

    # ------------------------------------------------------------------
    # Split
    # ------------------------------------------------------------------

    def split_pdf(
        self,
        input_path: Union[str, Path],
        output_dir: Union[str, Path],
        ranges: Optional[str] = None,
        progress: Optional[ProgressCallback] = None,
    ) -> List[str]:
        """Split a PDF into multiple documents.

        If *ranges* is provided, only the specified page ranges are
        extracted (each range becomes a separate file).  If *ranges* is
        ``None``, every page is saved as an individual file.

        Args:
            input_path: Path to the source PDF.
            output_dir: Directory for the split output files.
            ranges: Page range string, e.g. ``"1-3,5,7-10"``.  If
                ``None``, each page becomes its own file.
            progress: Optional progress callback.

        Returns:
            List of absolute paths to the created files.

        Raises:
            PDFRangeError: If the range string is invalid.
        """
        validate_pdf(input_path)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        doc = self._open_document(input_path)
        total_pages = doc.page_count
        stem = Path(input_path).stem
        result_paths: List[str] = []

        try:
            if ranges is not None:
                # Parse ranges and create one file per range group.
                groups = parse_page_ranges(ranges, total_pages)
                total = len(groups)
                for idx, (start, end) in enumerate(groups):
                    self._report_progress(
                        idx, total,
                        f"Extracting pages {start + 1}-{end + 1}",
                        progress,
                    )
                    new_doc = fitz.open()
                    new_doc.insert_pdf(doc, from_page=start, to_page=end)
                    out = output_dir / f"{stem}_pages_{start + 1}-{end + 1}.pdf"
                    new_doc.save(str(out), garbage=4, deflate=True)
                    new_doc.close()
                    result_paths.append(str(out.resolve()))
            else:
                # One file per page.
                total = total_pages
                for page_idx in range(total_pages):
                    self._report_progress(
                        page_idx, total,
                        f"Extracting page {page_idx + 1}",
                        progress,
                    )
                    new_doc = fitz.open()
                    new_doc.insert_pdf(
                        doc, from_page=page_idx, to_page=page_idx
                    )
                    out = output_dir / f"{stem}_page_{page_idx + 1}.pdf"
                    new_doc.save(str(out), garbage=4, deflate=True)
                    new_doc.close()
                    result_paths.append(str(out.resolve()))
        finally:
            doc.close()

        self._report_progress(
            len(result_paths), len(result_paths),
            "Split complete", progress,
        )
        self.logger.info(
            "Split '%s' into %d files in %s",
            input_path, len(result_paths), output_dir,
        )
        return result_paths

    # ------------------------------------------------------------------
    # PDF -> Images
    # ------------------------------------------------------------------

    def pdf_to_images(
        self,
        input_path: Union[str, Path],
        output_dir: Union[str, Path],
        dpi: int = 150,
        fmt: str = "png",
        progress: Optional[ProgressCallback] = None,
    ) -> List[str]:
        """Convert PDF pages to images.

        Args:
            input_path: Path to the source PDF.
            output_dir: Directory for output images.
            dpi: Resolution in dots per inch (default 150).
            fmt: Output image format - ``"png"``, ``"jpeg"``, or ``"ppm"``.
            progress: Optional progress callback.

        Returns:
            List of absolute paths to the created images.

        Raises:
            PDFConversionError: If conversion fails.
            ValueError: If *fmt* is unsupported.
        """
        supported_formats = {"png", "jpeg", "ppm"}
        if fmt.lower() not in supported_formats:
            raise ValueError(
                f"Unsupported format '{fmt}'. Supported: {supported_formats}"
            )

        validate_pdf(input_path)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        doc = self._open_document(input_path)
        stem = Path(input_path).stem
        zoom = dpi / 72  # PyMuPDF default is 72 DPI.
        matrix = fitz.Matrix(zoom, zoom)
        ext = fmt.lower()
        if ext == "jpeg":
            ext = "jpg"
        result_paths: List[str] = []

        try:
            total = doc.page_count
            for page_idx in range(total):
                self._report_progress(
                    page_idx, total,
                    f"Converting page {page_idx + 1}",
                    progress,
                )
                page = doc[page_idx]
                pix = page.get_pixmap(matrix=matrix, alpha=(ext == "png"))
                out = output_dir / f"{stem}_page_{page_idx + 1}.{ext}"
                pix.save(str(out))
                result_paths.append(str(out.resolve()))
        except Exception as exc:
            raise PDFConversionError(
                f"Failed to convert PDF to images: {exc}"
            ) from exc
        finally:
            doc.close()

        self._report_progress(
            len(result_paths), len(result_paths),
            "Conversion complete", progress,
        )
        self.logger.info(
            "Converted %d pages of '%s' to %s in %s",
            len(result_paths), input_path, fmt.upper(), output_dir,
        )
        return result_paths

    # ------------------------------------------------------------------
    # Images -> PDF
    # ------------------------------------------------------------------

    def images_to_pdf(
        self,
        image_list: List[Union[str, Path]],
        output_path: Union[str, Path],
        progress: Optional[ProgressCallback] = None,
    ) -> str:
        """Convert a list of images into a single PDF document.

        Supported image formats depend on what Pillow / fitz can handle,
        including PNG, JPEG, BMP, TIFF, GIF, and more.

        Args:
            image_list: List of image file paths.
            output_path: Path for the output PDF.
            progress: Optional progress callback.

        Returns:
            Absolute path to the created PDF.

        Raises:
            PDFFileError: If an image cannot be processed.
            ValueError: If *image_list* is empty.
        """
        if not image_list:
            raise ValueError("image_list must not be empty")

        self._ensure_output_dir(output_path)
        output_path = Path(output_path).resolve()

        doc = fitz.open()
        total = len(image_list)

        try:
            for idx, img_path in enumerate(image_list):
                img_path = Path(img_path)
                self._report_progress(
                    idx, total, f"Adding image: {img_path.name}", progress
                )
                if not img_path.exists():
                    raise PDFFileError(f"Image not found: {img_path}")

                try:
                    img = fitz.open(str(img_path))
                    rect = img[0].rect
                    pdf_page = doc.new_page(width=rect.width, height=rect.height)
                    pdf_page.insert_image(rect, filename=str(img_path))
                    img.close()
                except Exception as exc:
                    raise PDFFileError(
                        f"Failed to process image '{img_path}': {exc}"
                    ) from exc
        except Exception:
            doc.close()
            raise

        try:
            doc.save(str(output_path), garbage=4, deflate=True)
        except Exception as exc:
            raise PDFFileError(
                f"Failed to save PDF: {exc}"
            ) from exc
        finally:
            doc.close()

        self._report_progress(total, total, "Conversion complete", progress)
        self.logger.info(
            "Created PDF from %d images: %s", total, output_path
        )
        return str(output_path)

    # ------------------------------------------------------------------
    # Compress
    # ------------------------------------------------------------------

    def compress_pdf(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        quality: float = 0.7,
        progress: Optional[ProgressCallback] = None,
    ) -> str:
        """Compress a PDF to reduce file size.

        Compression is achieved through:
        - Removing unused objects (garbage collection).
        - Deflating streams.
        - Optionally re-encoding images at reduced quality.

        Args:
            input_path: Path to the source PDF.
            output_path: Path for the compressed output.
            quality: Image quality factor from 0.0 (max compression) to
                1.0 (best quality).  Default is 0.7.
            progress: Optional progress callback.

        Returns:
            Absolute path to the compressed PDF.

        Raises:
            PDFFileError: If compression fails.
            ValueError: If *quality* is out of range.
        """
        if not 0.0 <= quality <= 1.0:
            raise ValueError("quality must be between 0.0 and 1.0")

        validate_pdf(input_path)
        self._ensure_output_dir(output_path)
        output_path = Path(output_path).resolve()

        doc = self._open_document(input_path)
        total = doc.page_count

        self._report_progress(0, total, "Compressing...", progress)

        try:
            # Re-encode images at reduced quality.
            for page_idx in range(total):
                page = doc[page_idx]
                image_list = page.get_images(full=True)
                for img_info in image_list:
                    xref = img_info[0]
                    base_image = doc.extract_image(xref)
                    if base_image is None:
                        continue
                    img_bytes = base_image["image"]
                    img_ext = base_image["ext"].lower()

                    # Only re-encode raster images.
                    if img_ext not in ("png", "jpeg", "jpg"):
                        continue

                    try:
                        # Re-open the image to get dimensions.
                        img_pixmap = fitz.Pixmap(img_bytes)
                        if img_pixmap.n >= 5:
                            # CMYK or other >4-channel: skip.
                            img_pixmap = None
                            continue

                        # Convert to RGB if necessary.
                        if img_pixmap.n != 3:
                            new_pix = fitz.Pixmap(
                                fitz.csRGB, img_pixmap
                            )
                            img_pixmap = None
                            img_pixmap = new_pix

                        # Re-encode as JPEG with quality.
                        jpeg_bytes = img_pixmap.tobytes("jpeg", quality=quality)
                        doc._update_object(xref, jpeg_bytes)
                        img_pixmap = None
                    except Exception:
                        # If re-encoding fails for one image, skip it.
                        continue

                self._report_progress(
                    page_idx + 1, total,
                    f"Compressing page {page_idx + 1}",
                    progress,
                )

            # Save with garbage collection and deflation.
            doc.save(
                str(output_path),
                garbage=4,
                deflate=True,
                clean=True,
            )
        except Exception as exc:
            raise PDFFileError(
                f"Failed to compress PDF: {exc}"
            ) from exc
        finally:
            doc.close()

        original_size = get_file_size(input_path)
        compressed_size = get_file_size(output_path)
        self.logger.info(
            "Compressed '%s': %s -> %s",
            input_path, original_size, compressed_size,
        )
        return str(output_path)

    # ------------------------------------------------------------------
    # Watermark
    # ------------------------------------------------------------------

    def add_watermark(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        text: str = "",
        image_path: Optional[Union[str, Path]] = None,
        opacity: float = 0.3,
        position: str = "center",
        progress: Optional[ProgressCallback] = None,
    ) -> str:
        """Add a text or image watermark to every page of a PDF.

        Either *text* or *image_path* must be provided.  If both are
        given, the image watermark takes precedence.

        Args:
            input_path: Path to the source PDF.
            output_path: Path for the watermarked output.
            text: Watermark text string.
            image_path: Path to a watermark image file.
            opacity: Opacity from 0.0 (transparent) to 1.0 (opaque).
            position: One of ``"center"``, ``"top-left"``, ``"top-right"``,
                ``"bottom-left"``, ``"bottom-right"``, or ``"tile"``.
            progress: Optional progress callback.

        Returns:
            Absolute path to the watermarked PDF.

        Raises:
            ValueError: If neither *text* nor *image_path* is provided,
                or if *position* is invalid.
            PDFFileError: If the watermark cannot be applied.
        """
        valid_positions = {
            "center", "top-left", "top-right",
            "bottom-left", "bottom-right", "tile",
        }
        if position not in valid_positions:
            raise ValueError(
                f"Invalid position '{position}'. "
                f"Supported: {sorted(valid_positions)}"
            )

        if not text and image_path is None:
            raise ValueError("Either 'text' or 'image_path' must be provided")

        if not 0.0 <= opacity <= 1.0:
            raise ValueError("opacity must be between 0.0 and 1.0")

        validate_pdf(input_path)
        self._ensure_output_dir(output_path)
        output_path = Path(output_path).resolve()

        doc = self._open_document(input_path)
        total = doc.page_count

        try:
            for page_idx in range(total):
                page = doc[page_idx]
                self._report_progress(
                    page_idx, total,
                    f"Watermarking page {page_idx + 1}",
                    progress,
                )
                rect = page.rect

                if image_path is not None:
                    self._add_image_watermark(
                        page, rect, image_path, opacity, position
                    )
                else:
                    self._add_text_watermark(
                        page, rect, text, opacity, position
                    )

            doc.save(str(output_path), garbage=4, deflate=True)
        except Exception as exc:
            raise PDFFileError(
                f"Failed to add watermark: {exc}"
            ) from exc
        finally:
            doc.close()

        self._report_progress(total, total, "Watermark complete", progress)
        self.logger.info("Added watermark to '%s'", input_path)
        return str(output_path)

    def _add_text_watermark(
        self,
        page: fitz.Page,
        rect: fitz.Rect,
        text: str,
        opacity: float,
        position: str,
    ) -> None:
        """Render a text watermark on a single page."""
        # Determine font size relative to page dimensions.
        font_size = max(12, min(rect.width, rect.height) / 15)

        # Use the built-in "helv" font (Helvetica).
        font = fitz.Font("helv")
        text_length = font.text_length(text, fontsize=font_size)

        # Create a temporary PDF page to render text.
        tw = text_length + 4
        th = font_size + 4
        tmp_doc = fitz.open()
        tmp_page = tmp_doc.new_page(width=tw, height=th)

        shape = tmp_page.new_shape()
        shape.insert_text(
            fitz.Point(2, font_size + 2),
            text,
            fontsize=font_size,
            fontname="helv",
            color=(0.5, 0.5, 0.5),
        )
        shape.commit()

        # Render to pixmap with alpha channel at 2x for quality.
        mat = fitz.Matrix(2, 2)
        pix = tmp_page.get_pixmap(matrix=mat, alpha=True)
        tmp_doc.close()

        # Apply opacity to the alpha channel.
        n = pix.n  # Should be 4 (RGBA).
        w = pix.width
        h = pix.height
        samples = bytearray(pix.samples)

        for y in range(h):
            for x in range(w):
                idx = (y * w + x) * n
                samples[idx + 3] = int(samples[idx + 3] * opacity)

        # Create new pixmap with modified samples.
        # Pixmap(colorspace, width, height, samples, alpha)
        new_pix = fitz.Pixmap(fitz.csRGB, w, h, bytes(samples), 1)

        # Compute insertion point based on position.
        img_rect = fitz.Rect(0, 0, tw, th)
        target_rect = self._compute_position(rect, img_rect, position)

        page.insert_image(target_rect, pixmap=new_pix, overlay=True)

    def _add_image_watermark(
        self,
        page: fitz.Page,
        rect: fitz.Rect,
        image_path: Union[str, Path],
        opacity: float,
        position: str,
    ) -> None:
        """Render an image watermark on a single page."""
        img = fitz.open(str(image_path))
        img_rect = img[0].rect
        img.close()

        # Scale watermark to ~30% of page size.
        scale = min(
            rect.width * 0.3 / img_rect.width,
            rect.height * 0.3 / img_rect.height,
        )
        scaled_w = img_rect.width * scale
        scaled_h = img_rect.height * scale
        img_rect = fitz.Rect(0, 0, scaled_w, scaled_h)

        target_rect = self._compute_position(rect, img_rect, position)

        # Load image as pixmap to adjust opacity.
        pix = fitz.Pixmap(str(image_path))
        if pix.n >= 5:
            pix = fitz.Pixmap(fitz.csRGB, pix)

        w = pix.width
        h = pix.height
        n = pix.n  # Number of components (e.g. 3 for RGB, 4 for RGBA).

        if pix.alpha:
            # Image already has alpha: adjust it.
            samples = bytearray(pix.samples)
            for y in range(h):
                for x in range(w):
                    idx = (y * w + x) * n
                    samples[idx + n - 1] = int(
                        samples[idx + n - 1] * opacity
                    )
            new_pix = fitz.Pixmap(
                pix.colorspace, w, h, bytes(samples), 1
            )
        else:
            # No alpha: add one with the desired opacity.
            samples = bytearray()
            for y in range(h):
                for x in range(w):
                    idx = (y * w + x) * n
                    for c in range(n):
                        samples.append(pix.samples[idx + c])
                    samples.append(int(255 * opacity))
            new_pix = fitz.Pixmap(
                pix.colorspace, w, h, bytes(samples), 1
            )

        page.insert_image(target_rect, pixmap=new_pix, overlay=True)

    @staticmethod
    def _compute_position(
        page_rect: fitz.Rect,
        item_rect: fitz.Rect,
        position: str,
    ) -> fitz.Rect:
        """Compute the target rectangle for a watermark item."""
        pw, ph = page_rect.width, page_rect.height
        iw, ih = item_rect.width, item_rect.height

        if position == "center":
            x = (pw - iw) / 2
            y = (ph - ih) / 2
            return fitz.Rect(x, y, x + iw, y + ih)
        elif position == "top-left":
            return fitz.Rect(10, 10, 10 + iw, 10 + ih)
        elif position == "top-right":
            return fitz.Rect(pw - iw - 10, 10, pw - 10, 10 + ih)
        elif position == "bottom-left":
            return fitz.Rect(10, ph - ih - 10, 10 + iw, ph - 10)
        elif position == "bottom-right":
            return fitz.Rect(pw - iw - 10, ph - ih - 10, pw - 10, ph - 10)
        elif position == "tile":
            # For tiling, return a single tile rect; the caller would
            # need to repeat.  Here we just center it as a fallback.
            x = (pw - iw) / 2
            y = (ph - ih) / 2
            return fitz.Rect(x, y, x + iw, y + ih)
        else:
            # Default to center.
            x = (pw - iw) / 2
            y = (ph - ih) / 2
            return fitz.Rect(x, y, x + iw, y + ih)

    # ------------------------------------------------------------------
    # Encrypt / Decrypt
    # ------------------------------------------------------------------

    def encrypt_pdf(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        password: str,
        progress: Optional[ProgressCallback] = None,
    ) -> str:
        """Encrypt a PDF with a password.

        Args:
            input_path: Path to the source PDF.
            output_path: Path for the encrypted output.
            password: The password to protect the PDF.
            progress: Optional progress callback.

        Returns:
            Absolute path to the encrypted PDF.

        Raises:
            PDFPasswordError: If encryption fails.
        """
        if not password:
            raise PDFPasswordError("Password must not be empty")

        validate_pdf(input_path)
        self._ensure_output_dir(output_path)
        output_path = Path(output_path).resolve()

        doc = self._open_document(input_path)
        self._report_progress(0, 1, "Encrypting...", progress)

        try:
            # PyMuPDF uses RC4 128-bit by default via set_metadata + save.
            # For AES encryption, use the encrypt parameter in save.
            doc.save(
                str(output_path),
                encryption=fitz.PDF_ENCRYPT_AES_256,
                owner_pw=password,
                user_pw=password,
                garbage=4,
                deflate=True,
            )
        except Exception as exc:
            raise PDFPasswordError(
                f"Failed to encrypt PDF: {exc}"
            ) from exc
        finally:
            doc.close()

        self._report_progress(1, 1, "Encryption complete", progress)
        self.logger.info("Encrypted '%s' -> '%s'", input_path, output_path)
        return str(output_path)

    def decrypt_pdf(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        password: str,
        progress: Optional[ProgressCallback] = None,
    ) -> str:
        """Decrypt a password-protected PDF.

        Args:
            input_path: Path to the encrypted PDF.
            output_path: Path for the decrypted output.
            password: The password used to decrypt the PDF.
            progress: Optional progress callback.

        Returns:
            Absolute path to the decrypted PDF.

        Raises:
            PDFPasswordError: If decryption fails.
        """
        if not password:
            raise PDFPasswordError("Password must not be empty")

        validate_pdf(input_path)
        self._ensure_output_dir(output_path)
        output_path = Path(output_path).resolve()

        doc = self._open_document(input_path, password=password)
        self._report_progress(0, 1, "Decrypting...", progress)

        try:
            doc.save(
                str(output_path),
                garbage=4,
                deflate=True,
            )
        except Exception as exc:
            raise PDFPasswordError(
                f"Failed to decrypt PDF: {exc}"
            ) from exc
        finally:
            doc.close()

        self._report_progress(1, 1, "Decryption complete", progress)
        self.logger.info("Decrypted '%s' -> '%s'", input_path, output_path)
        return str(output_path)

    # ------------------------------------------------------------------
    # Rotate
    # ------------------------------------------------------------------

    def rotate_pages(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        rotation: int = 90,
        pages: Optional[List[int]] = None,
        progress: Optional[ProgressCallback] = None,
    ) -> str:
        """Rotate pages of a PDF.

        Args:
            input_path: Path to the source PDF.
            output_path: Path for the output PDF.
            rotation: Rotation angle in degrees. Must be a multiple of 90.
                Positive values rotate clockwise.
            pages: List of 1-based page numbers to rotate.  If ``None``,
                all pages are rotated.
            progress: Optional progress callback.

        Returns:
            Absolute path to the output PDF.

        Raises:
            ValueError: If *rotation* is not a multiple of 90.
            PDFRangeError: If page numbers are out of range.
        """
        if rotation % 90 != 0:
            raise ValueError("Rotation must be a multiple of 90 degrees")

        validate_pdf(input_path)
        self._ensure_output_dir(output_path)
        output_path = Path(output_path).resolve()

        doc = self._open_document(input_path)
        total = doc.page_count

        if pages is not None:
            for p in pages:
                if p < 1 or p > total:
                    raise PDFRangeError(
                        f"Page {p} is out of range (1-{total})"
                    )
            target_pages = [p - 1 for p in pages]  # Convert to 0-based.
        else:
            target_pages = list(range(total))

        try:
            processed = 0
            for page_idx in target_pages:
                page = doc[page_idx]
                page.set_rotation(rotation)
                processed += 1
                self._report_progress(
                    processed, len(target_pages),
                    f"Rotating page {page_idx + 1}",
                    progress,
                )

            doc.save(str(output_path), garbage=4, deflate=True)
        except Exception as exc:
            raise PDFFileError(
                f"Failed to rotate pages: {exc}"
            ) from exc
        finally:
            doc.close()

        self._report_progress(
            len(target_pages), len(target_pages),
            "Rotation complete", progress,
        )
        self.logger.info(
            "Rotated %d pages of '%s' by %d degrees",
            len(target_pages), input_path, rotation,
        )
        return str(output_path)

    # ------------------------------------------------------------------
    # Crop
    # ------------------------------------------------------------------

    def crop_pages(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        margin: float = 0,
        pages: Optional[List[int]] = None,
        progress: Optional[ProgressCallback] = None,
    ) -> str:
        """Crop pages of a PDF by reducing the page dimensions.

        A positive *margin* value crops the page inward by that many
        points (1 point = 1/72 inch).  A negative value adds a margin.

        Args:
            input_path: Path to the source PDF.
            output_path: Path for the output PDF.
            margin: Crop margin in points. Positive values crop inward.
            pages: List of 1-based page numbers to crop.  If ``None``,
                all pages are cropped.
            progress: Optional progress callback.

        Returns:
            Absolute path to the output PDF.
        """
        validate_pdf(input_path)
        self._ensure_output_dir(output_path)
        output_path = Path(output_path).resolve()

        doc = self._open_document(input_path)
        total = doc.page_count

        if pages is not None:
            for p in pages:
                if p < 1 or p > total:
                    raise PDFRangeError(
                        f"Page {p} is out of range (1-{total})"
                    )
            target_pages = [p - 1 for p in pages]
        else:
            target_pages = list(range(total))

        try:
            processed = 0
            for page_idx in target_pages:
                page = doc[page_idx]
                rect = page.rect
                new_rect = fitz.Rect(
                    rect.x0 + margin,
                    rect.y0 + margin,
                    rect.x1 - margin,
                    rect.y1 - margin,
                )
                page.set_cropbox(new_rect)
                page.set_mediabox(new_rect)
                processed += 1
                self._report_progress(
                    processed, len(target_pages),
                    f"Cropping page {page_idx + 1}",
                    progress,
                )

            doc.save(str(output_path), garbage=4, deflate=True)
        except Exception as exc:
            raise PDFFileError(
                f"Failed to crop pages: {exc}"
            ) from exc
        finally:
            doc.close()

        self._report_progress(
            len(target_pages), len(target_pages),
            "Crop complete", progress,
        )
        self.logger.info(
            "Cropped %d pages of '%s' with margin=%.1f",
            len(target_pages), input_path, margin,
        )
        return str(output_path)

    # ------------------------------------------------------------------
    # Metadata
    # ------------------------------------------------------------------

    def get_info(self, input_path: Union[str, Path]) -> Dict[str, Any]:
        """Get metadata and information about a PDF.

        Args:
            input_path: Path to the PDF file.

        Returns:
            Dictionary containing metadata fields such as ``title``,
            ``author``, ``subject``, ``keywords``, ``creator``,
            ``producer``, ``creationDate``, ``modDate``, ``page_count``,
            ``file_size``, and ``is_encrypted``.

        Raises:
            PDFFileError: If the file cannot be read.
        """
        validate_pdf(input_path)
        doc = self._open_document(input_path)

        try:
            meta = doc.metadata or {}
            info: Dict[str, Any] = {
                "title": meta.get("title", "") or "",
                "author": meta.get("author", "") or "",
                "subject": meta.get("subject", "") or "",
                "keywords": meta.get("keywords", "") or "",
                "creator": meta.get("creator", "") or "",
                "producer": meta.get("producer", "") or "",
                "creationDate": meta.get("creationDate", "") or "",
                "modDate": meta.get("modDate", "") or "",
                "page_count": doc.page_count,
                "file_size": get_file_size(input_path),
                "is_encrypted": doc.is_encrypted,
                "format": "PDF",
                "version": f"PDF {doc.metadata.get('format', 'unknown')}",
            }
        finally:
            doc.close()

        self.logger.info("Retrieved info for '%s'", input_path)
        return info

    def set_info(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        metadata: Dict[str, str],
        progress: Optional[ProgressCallback] = None,
    ) -> str:
        """Set metadata on a PDF.

        Args:
            input_path: Path to the source PDF.
            output_path: Path for the output PDF with updated metadata.
            metadata: Dictionary of metadata fields to set. Supported
                keys: ``title``, ``author``, ``subject``, ``keywords``,
                ``creator``, ``producer``.
            progress: Optional progress callback.

        Returns:
            Absolute path to the output PDF.

        Raises:
            PDFFileError: If the metadata cannot be set.
        """
        validate_pdf(input_path)
        self._ensure_output_dir(output_path)
        output_path = Path(output_path).resolve()

        doc = self._open_document(input_path)
        self._report_progress(0, 1, "Setting metadata...", progress)

        try:
            # Build new metadata dict, preserving existing fields.
            current = dict(doc.metadata) if doc.metadata else {}
            for key, value in metadata.items():
                if key in current:
                    current[key] = value

            doc.set_metadata(current)
            doc.save(str(output_path), garbage=4, deflate=True)
        except Exception as exc:
            raise PDFFileError(
                f"Failed to set metadata: {exc}"
            ) from exc
        finally:
            doc.close()

        self._report_progress(1, 1, "Metadata updated", progress)
        self.logger.info("Set metadata on '%s' -> '%s'", input_path, output_path)
        return str(output_path)

    # ------------------------------------------------------------------
    # Extract text
    # ------------------------------------------------------------------

    def extract_text(
        self,
        input_path: Union[str, Path],
        output_path: Optional[Union[str, Path]] = None,
        pages: Optional[List[int]] = None,
        progress: Optional[ProgressCallback] = None,
    ) -> str:
        """Extract text content from a PDF.

        Args:
            input_path: Path to the source PDF.
            output_path: If provided, extracted text is saved to this file.
            pages: List of 1-based page numbers to extract.  If ``None``,
                all pages are extracted.
            progress: Optional progress callback.

        Returns:
            The extracted text as a string.

        Raises:
            PDFRangeError: If page numbers are out of range.
            PDFFileError: If extraction fails.
        """
        validate_pdf(input_path)
        doc = self._open_document(input_path)
        total = doc.page_count

        if pages is not None:
            for p in pages:
                if p < 1 or p > total:
                    raise PDFRangeError(
                        f"Page {p} is out of range (1-{total})"
                    )
            target_pages = [p - 1 for p in pages]
        else:
            target_pages = list(range(total))

        all_text_parts: List[str] = []

        try:
            processed = 0
            for page_idx in target_pages:
                page = doc[page_idx]
                text = page.get_text("text")
                all_text_parts.append(
                    f"--- Page {page_idx + 1} ---\n{text}"
                )
                processed += 1
                self._report_progress(
                    processed, len(target_pages),
                    f"Extracting page {page_idx + 1}",
                    progress,
                )
        except Exception as exc:
            raise PDFFileError(
                f"Failed to extract text: {exc}"
            ) from exc
        finally:
            doc.close()

        full_text = "\n\n".join(all_text_parts)

        if output_path is not None:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(full_text, encoding="utf-8")
            self.logger.info(
                "Extracted text saved to '%s'", output_path
            )

        self._report_progress(
            len(target_pages), len(target_pages),
            "Text extraction complete", progress,
        )
        return full_text

    # ------------------------------------------------------------------
    # Extract images
    # ------------------------------------------------------------------

    def extract_images(
        self,
        input_path: Union[str, Path],
        output_dir: Union[str, Path],
        progress: Optional[ProgressCallback] = None,
    ) -> List[str]:
        """Extract all embedded images from a PDF.

        Args:
            input_path: Path to the source PDF.
            output_dir: Directory for extracted images.
            progress: Optional progress callback.

        Returns:
            List of absolute paths to extracted image files.

        Raises:
            PDFFileError: If extraction fails.
        """
        validate_pdf(input_path)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        doc = self._open_document(input_path)
        stem = Path(input_path).stem
        result_paths: List[str] = []

        try:
            total_images = 0
            # Count total images first for progress reporting.
            for page_idx in range(doc.page_count):
                total_images += len(doc[page_idx].get_images(full=True))

            if total_images == 0:
                self.logger.info("No images found in '%s'", input_path)
                return result_paths

            processed = 0
            for page_idx in range(doc.page_count):
                page = doc[page_idx]
                image_list = page.get_images(full=True)

                for img_idx, img_info in enumerate(image_list):
                    xref = img_info[0]
                    base_image = doc.extract_image(xref)
                    if base_image is None:
                        continue

                    img_bytes = base_image["image"]
                    img_ext = base_image.get("ext", "png")

                    out_name = (
                        f"{stem}_page{page_idx + 1}"
                        f"_img{img_idx + 1}.{img_ext}"
                    )
                    out_path = output_dir / out_name
                    out_path.write_bytes(img_bytes)
                    result_paths.append(str(out_path.resolve()))

                    processed += 1
                    self._report_progress(
                        processed, total_images,
                        f"Extracting image {processed}/{total_images}",
                        progress,
                    )
        except Exception as exc:
            raise PDFFileError(
                f"Failed to extract images: {exc}"
            ) from exc
        finally:
            doc.close()

        self._report_progress(
            len(result_paths), len(result_paths),
            "Image extraction complete", progress,
        )
        self.logger.info(
            "Extracted %d images from '%s' to %s",
            len(result_paths), input_path, output_dir,
        )
        return result_paths

    # ------------------------------------------------------------------
    # Page count
    # ------------------------------------------------------------------

    def page_count(self, input_path: Union[str, Path]) -> int:
        """Return the number of pages in a PDF.

        Args:
            input_path: Path to the PDF file.

        Returns:
            Number of pages.

        Raises:
            PDFFileError: If the file cannot be opened.
        """
        validate_pdf(input_path)
        doc = self._open_document(input_path)
        count = doc.page_count
        doc.close()
        return count
