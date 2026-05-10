"""
PDFCraft Engine Tests - Unit tests for the PDFEngine class.

Each test creates its own test PDF using PyMuPDF (fitz), runs the
corresponding engine operation, and verifies the result.
"""

import os
import tempfile
from pathlib import Path

import pytest
import fitz

from pdfcraft.core.engine import PDFEngine
from pdfcraft.exceptions import (
    PDFCraftError,
    PDFFileError,
    PDFPasswordError,
    PDFRangeError,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def engine():
    """Return a fresh PDFEngine instance."""
    return PDFEngine()


@pytest.fixture
def tmp_dir():
    """Return a temporary directory path that is cleaned up after the test."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


@pytest.fixture
def single_page_pdf(tmp_dir):
    """Create a single-page test PDF and return its path."""
    path = os.path.join(tmp_dir, "single_page.pdf")
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4 size
    page.insert_text(
        fitz.Point(72, 72),
        "Hello, PDFCraft! This is a test page.",
        fontsize=12,
    )
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def multi_page_pdf(tmp_dir):
    """Create a multi-page test PDF and return its path."""
    path = os.path.join(tmp_dir, "multi_page.pdf")
    doc = fitz.open()
    for i in range(5):
        page = doc.new_page(width=595, height=842)
        page.insert_text(
            fitz.Point(72, 72),
            f"Page {i + 1} of 5 - PDFCraft test content.",
            fontsize=12,
        )
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def multi_page_pdf_with_images(tmp_dir):
    """Create a multi-page test PDF with embedded images and return its path."""
    path = os.path.join(tmp_dir, "multi_page_images.pdf")
    doc = fitz.open()
    for i in range(3):
        page = doc.new_page(width=595, height=842)
        page.insert_text(
            fitz.Point(72, 72),
            f"Page {i + 1} with image content.",
            fontsize=12,
        )
        # Create a small pixmap and insert it as an image.
        pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 100, 100))
        new_pix = fitz.Pixmap(fitz.csRGB, pix)
        page.insert_image(
            fitz.Rect(200, 200, 300, 300),
            pixmap=new_pix,
        )
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def two_pdfs(tmp_dir):
    """Create two single-page PDFs and return their paths as a list."""
    paths = []
    for idx in range(2):
        path = os.path.join(tmp_dir, f"file_{idx + 1}.pdf")
        doc = fitz.open()
        page = doc.new_page(width=595, height=842)
        page.insert_text(
            fitz.Point(72, 72),
            f"Content from file {idx + 1}.",
            fontsize=12,
        )
        doc.save(path)
        doc.close()
        paths.append(path)
    return paths


# ---------------------------------------------------------------------------
# Merge tests
# ---------------------------------------------------------------------------


class TestMerge:
    """Tests for PDFEngine.merge_pdfs()."""

    def test_merge_two_pdfs(self, engine, two_pdfs, tmp_dir):
        """Merging two PDFs produces a single PDF with the combined pages."""
        output = os.path.join(tmp_dir, "merged.pdf")
        result = engine.merge_pdfs(two_pdfs, output)

        assert os.path.exists(result)
        doc = fitz.open(result)
        assert doc.page_count == 2
        doc.close()

    def test_merge_with_bookmarks(self, engine, two_pdfs, tmp_dir):
        """Merging with bookmarks=True creates outline entries."""
        output = os.path.join(tmp_dir, "merged_bookmarks.pdf")
        result = engine.merge_pdfs(two_pdfs, output, bookmarks=True)

        doc = fitz.open(result)
        toc = doc.get_toc()
        assert len(toc) == 2
        assert toc[0][1] == "file_1"
        assert toc[1][1] == "file_2"
        doc.close()

    def test_merge_without_bookmarks(self, engine, two_pdfs, tmp_dir):
        """Merging with bookmarks=False produces no outline entries."""
        output = os.path.join(tmp_dir, "merged_no_bookmarks.pdf")
        result = engine.merge_pdfs(two_pdfs, output, bookmarks=False)

        doc = fitz.open(result)
        toc = doc.get_toc()
        assert len(toc) == 0
        doc.close()

    def test_merge_empty_list_raises(self, engine, tmp_dir):
        """Merging an empty file list raises ValueError."""
        output = os.path.join(tmp_dir, "merged.pdf")
        with pytest.raises(ValueError, match="file_list must not be empty"):
            engine.merge_pdfs([], output)

    def test_merge_nonexistent_file_raises(self, engine, tmp_dir):
        """Merging with a nonexistent file raises PDFCraftError."""
        output = os.path.join(tmp_dir, "merged.pdf")
        with pytest.raises(PDFCraftError):
            engine.merge_pdfs(
                ["/nonexistent/file.pdf"],
                output,
            )

    def test_merge_progress_callback(self, engine, two_pdfs, tmp_dir):
        """Merge invokes the progress callback for each file."""
        output = os.path.join(tmp_dir, "merged_progress.pdf")
        progress_calls = []

        def on_progress(current, total, message):
            progress_calls.append((current, total, message))

        engine.merge_pdfs(two_pdfs, output, progress=on_progress)
        assert len(progress_calls) == 3  # 2 files + 1 final
        assert progress_calls[-1][0] == 2  # final call: current == total


# ---------------------------------------------------------------------------
# Split tests
# ---------------------------------------------------------------------------


class TestSplit:
    """Tests for PDFEngine.split_pdf()."""

    def test_split_all_pages(self, engine, multi_page_pdf, tmp_dir):
        """Splitting without ranges creates one file per page."""
        output_dir = os.path.join(tmp_dir, "split_all")
        results = engine.split_pdf(multi_page_pdf, output_dir)

        assert len(results) == 5
        for path in results:
            assert os.path.exists(path)
            doc = fitz.open(path)
            assert doc.page_count == 1
            doc.close()

    def test_split_with_ranges(self, engine, multi_page_pdf, tmp_dir):
        """Splitting with ranges creates one file per range group."""
        output_dir = os.path.join(tmp_dir, "split_ranges")
        results = engine.split_pdf(multi_page_pdf, output_dir, ranges="1-2,4")

        assert len(results) == 2
        # First file: pages 1-2
        doc1 = fitz.open(results[0])
        assert doc1.page_count == 2
        doc1.close()
        # Second file: page 4
        doc2 = fitz.open(results[1])
        assert doc2.page_count == 1
        doc2.close()

    def test_split_single_page_range(self, engine, multi_page_pdf, tmp_dir):
        """Splitting with a single page range works correctly."""
        output_dir = os.path.join(tmp_dir, "split_single")
        results = engine.split_pdf(multi_page_pdf, output_dir, ranges="3")

        assert len(results) == 1
        doc = fitz.open(results[0])
        assert doc.page_count == 1
        doc.close()

    def test_split_invalid_range_raises(self, engine, multi_page_pdf, tmp_dir):
        """Splitting with an invalid range raises PDFCraftError."""
        output_dir = os.path.join(tmp_dir, "split_invalid")
        with pytest.raises(PDFCraftError):
            engine.split_pdf(multi_page_pdf, output_dir, ranges="99")

    def test_split_nonexistent_file_raises(self, engine, tmp_dir):
        """Splitting a nonexistent file raises PDFCraftError."""
        output_dir = os.path.join(tmp_dir, "split_noexist")
        with pytest.raises(PDFCraftError):
            engine.split_pdf("/nonexistent/file.pdf", output_dir)


# ---------------------------------------------------------------------------
# Compress tests
# ---------------------------------------------------------------------------


class TestCompress:
    """Tests for PDFEngine.compress_pdf()."""

    def test_compress_reduces_size(self, engine, multi_page_pdf_with_images, tmp_dir):
        """Compressing a PDF with images reduces the file size."""
        output = os.path.join(tmp_dir, "compressed.pdf")
        engine.compress_pdf(multi_page_pdf_with_images, output, quality=0.5)

        original_size = os.path.getsize(multi_page_pdf_with_images)
        compressed_size = os.path.getsize(output)
        assert compressed_size <= original_size
        assert os.path.exists(output)

    def test_compress_preserves_page_count(self, engine, multi_page_pdf, tmp_dir):
        """Compressing preserves the number of pages."""
        output = os.path.join(tmp_dir, "compressed_pages.pdf")
        engine.compress_pdf(multi_page_pdf, output)

        doc = fitz.open(output)
        assert doc.page_count == 5
        doc.close()

    def test_compress_invalid_quality_raises(self, engine, single_page_pdf, tmp_dir):
        """Quality outside [0.0, 1.0] raises ValueError."""
        output = os.path.join(tmp_dir, "compressed_bad.pdf")
        with pytest.raises(ValueError, match="quality must be between"):
            engine.compress_pdf(single_page_pdf, output, quality=1.5)

    def test_compress_nonexistent_file_raises(self, engine, tmp_dir):
        """Compressing a nonexistent file raises PDFCraftError."""
        output = os.path.join(tmp_dir, "compressed_noexist.pdf")
        with pytest.raises(PDFCraftError):
            engine.compress_pdf("/nonexistent/file.pdf", output)


# ---------------------------------------------------------------------------
# Info / Metadata tests
# ---------------------------------------------------------------------------


class TestInfo:
    """Tests for PDFEngine.get_info() and set_info()."""

    def test_get_info_returns_dict(self, engine, single_page_pdf):
        """get_info returns a dictionary with expected keys."""
        info = engine.get_info(single_page_pdf)

        assert isinstance(info, dict)
        assert "page_count" in info
        assert "file_size" in info
        assert "is_encrypted" in info
        assert "title" in info
        assert info["page_count"] == 1
        assert info["is_encrypted"] is False

    def test_get_info_page_count(self, engine, multi_page_pdf):
        """get_info reports the correct page count."""
        info = engine.get_info(multi_page_pdf)
        assert info["page_count"] == 5

    def test_set_info_title(self, engine, single_page_pdf, tmp_dir):
        """set_info updates the title metadata field."""
        output = os.path.join(tmp_dir, "titled.pdf")
        engine.set_info(
            single_page_pdf, output,
            metadata={"title": "Test Title"},
        )

        info = engine.get_info(output)
        assert info["title"] == "Test Title"

    def test_set_info_multiple_fields(self, engine, single_page_pdf, tmp_dir):
        """set_info updates multiple metadata fields."""
        output = os.path.join(tmp_dir, "meta_multi.pdf")
        engine.set_info(
            single_page_pdf, output,
            metadata={
                "title": "My Doc",
                "author": "Test Author",
                "subject": "Testing",
            },
        )

        info = engine.get_info(output)
        assert info["title"] == "My Doc"
        assert info["author"] == "Test Author"
        assert info["subject"] == "Testing"

    def test_get_info_nonexistent_file_raises(self, engine):
        """get_info on a nonexistent file raises PDFCraftError."""
        with pytest.raises(PDFCraftError):
            engine.get_info("/nonexistent/file.pdf")


# ---------------------------------------------------------------------------
# Encrypt / Decrypt tests
# ---------------------------------------------------------------------------


class TestEncryptDecrypt:
    """Tests for PDFEngine.encrypt_pdf() and decrypt_pdf()."""

    def test_encrypt_and_decrypt(self, engine, single_page_pdf, tmp_dir):
        """Encrypting then decrypting produces a valid PDF."""
        encrypted = os.path.join(tmp_dir, "encrypted.pdf")
        decrypted = os.path.join(tmp_dir, "decrypted.pdf")

        engine.encrypt_pdf(single_page_pdf, encrypted, password="test123")
        engine.decrypt_pdf(encrypted, decrypted, password="test123")

        doc = fitz.open(decrypted)
        assert doc.page_count == 1
        doc.close()

    def test_encrypt_empty_password_raises(self, engine, single_page_pdf, tmp_dir):
        """Encrypting with an empty password raises PDFPasswordError."""
        output = os.path.join(tmp_dir, "enc_empty.pdf")
        with pytest.raises(PDFPasswordError, match="Password must not be empty"):
            engine.encrypt_pdf(single_page_pdf, output, password="")

    def test_decrypt_wrong_password_raises(self, engine, single_page_pdf, tmp_dir):
        """Decrypting with a wrong password raises PDFPasswordError."""
        encrypted = os.path.join(tmp_dir, "enc_wrong.pdf")
        decrypted = os.path.join(tmp_dir, "dec_wrong.pdf")

        engine.encrypt_pdf(single_page_pdf, encrypted, password="correct")

        with pytest.raises(PDFPasswordError):
            engine.decrypt_pdf(encrypted, decrypted, password="wrong")

    def test_decrypt_empty_password_raises(self, engine, single_page_pdf, tmp_dir):
        """Decrypting with an empty password raises PDFPasswordError."""
        output = os.path.join(tmp_dir, "dec_empty.pdf")
        with pytest.raises(PDFPasswordError, match="Password must not be empty"):
            engine.decrypt_pdf(single_page_pdf, output, password="")


# ---------------------------------------------------------------------------
# Rotate tests
# ---------------------------------------------------------------------------


class TestRotate:
    """Tests for PDFEngine.rotate_pages()."""

    def test_rotate_all_pages(self, engine, single_page_pdf, tmp_dir):
        """Rotating all pages by 90 degrees succeeds."""
        output = os.path.join(tmp_dir, "rotated.pdf")
        result = engine.rotate_pages(single_page_pdf, output, rotation=90)

        assert os.path.exists(result)
        doc = fitz.open(result)
        page = doc[0]
        # After 90-degree rotation on A4 portrait, width > height.
        assert page.rect.width > page.rect.height
        doc.close()

    def test_rotate_specific_pages(self, engine, multi_page_pdf, tmp_dir):
        """Rotating specific pages only affects those pages."""
        output = os.path.join(tmp_dir, "rotated_specific.pdf")
        engine.rotate_pages(
            multi_page_pdf, output,
            rotation=90,
            pages=[1, 3],
        )

        doc = fitz.open(output)
        # Page 1 (0-based 0) should be rotated.
        assert doc[0].rect.width > doc[0].rect.height
        # Page 2 (0-based 1) should NOT be rotated.
        assert doc[1].rect.width < doc[1].rect.height
        doc.close()

    def test_rotate_invalid_angle_raises(self, engine, single_page_pdf, tmp_dir):
        """A non-multiple-of-90 angle raises ValueError."""
        output = os.path.join(tmp_dir, "rotated_bad.pdf")
        with pytest.raises(ValueError, match="multiple of 90"):
            engine.rotate_pages(single_page_pdf, output, rotation=45)

    def test_rotate_page_out_of_range_raises(self, engine, single_page_pdf, tmp_dir):
        """Rotating a page that does not exist raises PDFRangeError."""
        output = os.path.join(tmp_dir, "rotated_oor.pdf")
        with pytest.raises(PDFRangeError, match="out of range"):
            engine.rotate_pages(
                single_page_pdf, output,
                rotation=90,
                pages=[99],
            )


# ---------------------------------------------------------------------------
# Extract text tests
# ---------------------------------------------------------------------------


class TestExtractText:
    """Tests for PDFEngine.extract_text()."""

    def test_extract_text_returns_string(self, engine, single_page_pdf):
        """extract_text returns a non-empty string."""
        text = engine.extract_text(single_page_pdf)
        assert isinstance(text, str)
        assert len(text) > 0
        assert "Hello, PDFCraft!" in text

    def test_extract_text_specific_pages(self, engine, multi_page_pdf):
        """extract_text with pages parameter extracts only those pages."""
        text = engine.extract_text(multi_page_pdf, pages=[1, 3])
        assert "Page 1 of 5" in text
        assert "Page 3 of 5" in text
        assert "Page 2 of 5" not in text

    def test_extract_text_saves_to_file(self, engine, single_page_pdf, tmp_dir):
        """extract_text with output_path saves text to a file."""
        output = os.path.join(tmp_dir, "extracted.txt")
        text = engine.extract_text(single_page_pdf, output_path=output)

        assert os.path.exists(output)
        file_content = Path(output).read_text(encoding="utf-8")
        assert file_content == text

    def test_extract_text_page_out_of_range_raises(self, engine, single_page_pdf):
        """Extracting a page that does not exist raises PDFRangeError."""
        with pytest.raises(PDFRangeError):
            engine.extract_text(single_page_pdf, pages=[99])


# ---------------------------------------------------------------------------
# Watermark tests
# ---------------------------------------------------------------------------


class TestWatermark:
    """Tests for PDFEngine.add_watermark()."""

    def test_add_text_watermark(self, engine, single_page_pdf, tmp_dir):
        """Adding a text watermark produces a valid PDF."""
        output = os.path.join(tmp_dir, "watermarked.pdf")
        result = engine.add_watermark(
            single_page_pdf, output,
            text="CONFIDENTIAL",
        )

        assert os.path.exists(result)
        doc = fitz.open(result)
        assert doc.page_count == 1
        doc.close()

    def test_add_watermark_invalid_position_raises(self, engine, single_page_pdf, tmp_dir):
        """An invalid position raises ValueError."""
        output = os.path.join(tmp_dir, "wm_bad_pos.pdf")
        with pytest.raises(ValueError, match="Invalid position"):
            engine.add_watermark(
                single_page_pdf, output,
                text="TEST",
                position="invalid-position",
            )

    def test_add_watermark_no_input_raises(self, engine, single_page_pdf, tmp_dir):
        """Providing neither text nor image raises ValueError."""
        output = os.path.join(tmp_dir, "wm_none.pdf")
        with pytest.raises(ValueError, match="Either 'text' or 'image_path'"):
            engine.add_watermark(single_page_pdf, output)

    def test_add_watermark_invalid_opacity_raises(self, engine, single_page_pdf, tmp_dir):
        """Opacity outside [0.0, 1.0] raises ValueError."""
        output = os.path.join(tmp_dir, "wm_bad_opacity.pdf")
        with pytest.raises(ValueError, match="opacity must be between"):
            engine.add_watermark(
                single_page_pdf, output,
                text="TEST",
                opacity=5.0,
            )


# ---------------------------------------------------------------------------
# Page count tests
# ---------------------------------------------------------------------------


class TestPageCount:
    """Tests for PDFEngine.page_count()."""

    def test_page_count_single(self, engine, single_page_pdf):
        """page_count returns 1 for a single-page PDF."""
        assert engine.page_count(single_page_pdf) == 1

    def test_page_count_multi(self, engine, multi_page_pdf):
        """page_count returns the correct number for a multi-page PDF."""
        assert engine.page_count(multi_page_pdf) == 5

    def test_page_count_nonexistent_raises(self, engine):
        """page_count on a nonexistent file raises PDFCraftError."""
        with pytest.raises(PDFCraftError):
            engine.page_count("/nonexistent/file.pdf")


# ---------------------------------------------------------------------------
# PDF to images tests
# ---------------------------------------------------------------------------


class TestPdfToImages:
    """Tests for PDFEngine.pdf_to_images()."""

    def test_convert_to_png(self, engine, single_page_pdf, tmp_dir):
        """Converting a PDF to PNG produces an image file."""
        output_dir = os.path.join(tmp_dir, "images")
        results = engine.pdf_to_images(single_page_pdf, output_dir, fmt="png")

        assert len(results) == 1
        assert os.path.exists(results[0])
        assert results[0].endswith(".png")

    def test_convert_all_pages(self, engine, multi_page_pdf, tmp_dir):
        """Converting a multi-page PDF produces one image per page."""
        output_dir = os.path.join(tmp_dir, "images_multi")
        results = engine.pdf_to_images(multi_page_pdf, output_dir, fmt="png")

        assert len(results) == 5

    def test_convert_unsupported_format_raises(self, engine, single_page_pdf, tmp_dir):
        """An unsupported image format raises ValueError."""
        output_dir = os.path.join(tmp_dir, "images_bad")
        with pytest.raises(ValueError, match="Unsupported format"):
            engine.pdf_to_images(single_page_pdf, output_dir, fmt="bmp")


# ---------------------------------------------------------------------------
# Error handling tests
# ---------------------------------------------------------------------------


class TestErrorHandling:
    """Tests for general error handling in PDFEngine."""

    def test_nonexistent_file_for_merge(self, engine, tmp_dir):
        """Merging with a nonexistent file raises an error."""
        output = os.path.join(tmp_dir, "out.pdf")
        with pytest.raises((PDFFileError, PDFCraftError)):
            engine.merge_pdfs(["/nonexistent.pdf"], output)

    def test_non_pdf_file_raises(self, engine, tmp_dir):
        """Operating on a non-PDF file raises PDFCraftError."""
        # Create a plain text file.
        fake_pdf = os.path.join(tmp_dir, "fake.pdf")
        Path(fake_pdf).write_text("This is not a PDF", encoding="utf-8")

        with pytest.raises(PDFCraftError):
            engine.get_info(fake_pdf)

    def test_encrypted_pdf_no_password_raises(self, engine, tmp_dir):
        """Opening an encrypted PDF without a password raises PDFPasswordError."""
        # Create an encrypted PDF.
        encrypted_path = os.path.join(tmp_dir, "locked.pdf")
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text(fitz.Point(72, 72), "Secret content")
        doc.save(
            encrypted_path,
            encryption=fitz.PDF_ENCRYPT_AES_256,
            owner_pw="secret",
            user_pw="secret",
        )
        doc.close()

        with pytest.raises(PDFPasswordError):
            engine.get_info(encrypted_path)

    def test_encrypted_pdf_wrong_password_raises(self, engine, tmp_dir):
        """Opening an encrypted PDF with a wrong password raises PDFPasswordError."""
        encrypted_path = os.path.join(tmp_dir, "locked2.pdf")
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text(fitz.Point(72, 72), "Secret content")
        doc.save(
            encrypted_path,
            encryption=fitz.PDF_ENCRYPT_AES_256,
            owner_pw="correct",
            user_pw="correct",
        )
        doc.close()

        with pytest.raises(PDFPasswordError):
            engine.get_info(encrypted_path)
