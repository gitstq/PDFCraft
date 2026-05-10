"""
PDFCraft Helper Tests - Unit tests for helper utility functions.

Tests cover validate_pdf, get_file_size, format_file_size,
generate_output_path, and parse_page_ranges.
"""

import os
import tempfile
from pathlib import Path

import pytest
import fitz

from pdfcraft.utils.helpers import (
    validate_pdf,
    get_file_size,
    format_file_size,
    generate_output_path,
    parse_page_ranges,
)
from pdfcraft.exceptions import PDFCraftError


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def tmp_dir():
    """Return a temporary directory path that is cleaned up after the test."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


@pytest.fixture
def valid_pdf(tmp_dir):
    """Create a valid test PDF and return its path."""
    path = os.path.join(tmp_dir, "valid.pdf")
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text(fitz.Point(72, 72), "Test content")
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def empty_pdf(tmp_dir):
    """Create an empty (0-byte) file with .pdf extension."""
    path = os.path.join(tmp_dir, "empty.pdf")
    Path(path).write_bytes(b"")
    return path


@pytest.fixture
def non_pdf_file(tmp_dir):
    """Create a non-PDF text file."""
    path = os.path.join(tmp_dir, "notes.txt")
    Path(path).write_text("This is not a PDF", encoding="utf-8")
    return path


@pytest.fixture
def fake_pdf(tmp_dir):
    """Create a file with .pdf extension but non-PDF content."""
    path = os.path.join(tmp_dir, "fake.pdf")
    Path(path).write_text("Not a real PDF content", encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# validate_pdf tests
# ---------------------------------------------------------------------------


class TestValidatePdf:
    """Tests for validate_pdf()."""

    def test_valid_pdf_returns_path(self, valid_pdf):
        """validate_pdf returns a resolved Path for a valid PDF."""
        result = validate_pdf(valid_pdf)
        assert isinstance(result, Path)
        assert result.exists()

    def test_nonexistent_file_raises(self):
        """validate_pdf raises PDFCraftError for a nonexistent file."""
        with pytest.raises(PDFCraftError, match="does not exist"):
            validate_pdf("/nonexistent/file.pdf")

    def test_directory_raises(self, tmp_dir):
        """validate_pdf raises PDFCraftError when given a directory."""
        with pytest.raises(PDFCraftError, match="not a file"):
            validate_pdf(tmp_dir)

    def test_empty_file_raises(self, empty_pdf):
        """validate_pdf raises PDFCraftError for an empty file."""
        with pytest.raises(PDFCraftError, match="empty"):
            validate_pdf(empty_pdf)

    def test_non_pdf_extension_raises(self, non_pdf_file):
        """validate_pdf raises PDFCraftError for non-.pdf extension."""
        with pytest.raises(PDFCraftError, match="does not have a .pdf extension"):
            validate_pdf(non_pdf_file)

    def test_fake_pdf_content_raises(self, fake_pdf):
        """validate_pdf raises PDFCraftError for non-PDF magic bytes."""
        with pytest.raises(PDFCraftError, match="does not appear to be a valid PDF"):
            validate_pdf(fake_pdf)


# ---------------------------------------------------------------------------
# format_file_size tests
# ---------------------------------------------------------------------------


class TestFormatFileSize:
    """Tests for format_file_size()."""

    def test_zero_bytes(self):
        """0 bytes returns '0 B'."""
        assert format_file_size(0) == "0 B"

    def test_negative_bytes(self):
        """Negative bytes returns '0 B'."""
        assert format_file_size(-100) == "0 B"

    def test_bytes(self):
        """Small byte counts return plain bytes."""
        assert format_file_size(500) == "500 B"
        assert format_file_size(1023) == "1023 B"

    def test_kibibytes(self):
        """1024+ bytes are formatted as KiB."""
        assert format_file_size(1024) == "1.00 KiB"
        assert format_file_size(1536) == "1.50 KiB"
        assert format_file_size(2048) == "2.00 KiB"

    def test_mebibytes(self):
        """1048576+ bytes are formatted as MiB."""
        assert format_file_size(1048576) == "1.00 MiB"
        assert format_file_size(1572864) == "1.50 MiB"

    def test_gibibytes(self):
        """1073741824+ bytes are formatted as GiB."""
        assert format_file_size(1073741824) == "1.00 GiB"

    def test_tebibytes(self):
        """Very large sizes are formatted as TiB."""
        assert format_file_size(1099511627776) == "1.00 TiB"


# ---------------------------------------------------------------------------
# get_file_size tests
# ---------------------------------------------------------------------------


class TestGetFileSize:
    """Tests for get_file_size()."""

    def test_existing_file(self, valid_pdf):
        """get_file_size returns a formatted size string for an existing file."""
        result = get_file_size(valid_pdf)
        assert isinstance(result, str)
        assert "B" in result or "KiB" in result or "MiB" in result

    def test_nonexistent_file_raises(self):
        """get_file_size raises PDFCraftError for a nonexistent file."""
        with pytest.raises(PDFCraftError, match="does not exist"):
            get_file_size("/nonexistent/file.pdf")


# ---------------------------------------------------------------------------
# generate_output_path tests
# ---------------------------------------------------------------------------


class TestGenerateOutputPath:
    """Tests for generate_output_path()."""

    def test_default_same_directory(self, valid_pdf):
        """Without output_dir, the output is placed alongside the input."""
        result = generate_output_path(valid_pdf, "_processed")
        parent = Path(valid_pdf).parent
        expected = parent / (Path(valid_pdf).stem + "_processed.pdf")
        assert result == str(expected.resolve())

    def test_custom_output_dir(self, valid_pdf, tmp_dir):
        """With output_dir, the output is placed in that directory."""
        out_dir = os.path.join(tmp_dir, "output")
        result = generate_output_path(valid_pdf, "_processed", output_dir=out_dir)
        expected = Path(out_dir) / (Path(valid_pdf).stem + "_processed.pdf")
        assert result == str(expected.resolve())

    def test_custom_extension(self, valid_pdf):
        """A custom extension overrides the original."""
        result = generate_output_path(valid_pdf, "", ext=".txt")
        expected = Path(valid_pdf).parent / (Path(valid_pdf).stem + ".txt")
        assert result == str(expected.resolve())

    def test_empty_suffix(self, valid_pdf):
        """An empty suffix produces the original stem with new ext."""
        result = generate_output_path(valid_pdf, "", ext=".pdf")
        expected = Path(valid_pdf).parent / (Path(valid_pdf).stem + ".pdf")
        assert result == str(expected.resolve())

    def test_output_dir_created(self, valid_pdf, tmp_dir):
        """The output directory is created if it does not exist."""
        out_dir = os.path.join(tmp_dir, "new_subdir", "nested")
        result = generate_output_path(valid_pdf, "_out", output_dir=out_dir)
        assert os.path.isdir(out_dir)


# ---------------------------------------------------------------------------
# parse_page_ranges tests
# ---------------------------------------------------------------------------


class TestParsePageRanges:
    """Tests for parse_page_ranges()."""

    def test_single_page(self):
        """A single page number returns a single range tuple."""
        result = parse_page_ranges("3", 10)
        assert result == [(2, 2)]

    def test_range(self):
        """A page range returns the correct 0-based tuple."""
        result = parse_page_ranges("1-3", 10)
        assert result == [(0, 2)]

    def test_mixed_ranges(self):
        """Mixed single pages and ranges are parsed correctly."""
        result = parse_page_ranges("1-3,5,7-10", 10)
        assert result == [(0, 2), (4, 4), (6, 9)]

    def test_open_ended_range(self):
        """An open-ended range goes to the last page."""
        result = parse_page_ranges("5-", 10)
        assert result == [(4, 9)]

    def test_overlapping_ranges_merged(self):
        """Overlapping ranges are merged."""
        result = parse_page_ranges("1-3,3-5", 10)
        assert result == [(0, 4)]

    def test_adjacent_ranges_merged(self):
        """Adjacent ranges are merged."""
        result = parse_page_ranges("1-3,4-6", 10)
        assert result == [(0, 5)]

    def test_empty_string_raises(self):
        """An empty range string raises PDFCraftError."""
        with pytest.raises(PDFCraftError, match="empty"):
            parse_page_ranges("", 10)

    def test_whitespace_only_raises(self):
        """A whitespace-only range string raises PDFCraftError."""
        with pytest.raises(PDFCraftError, match="empty"):
            parse_page_ranges("   ", 10)

    def test_invalid_page_number_raises(self):
        """A non-integer page number raises PDFCraftError."""
        with pytest.raises(PDFCraftError, match="not a valid integer"):
            parse_page_ranges("abc", 10)

    def test_page_out_of_range_raises(self):
        """A page number exceeding total_pages raises PDFCraftError."""
        with pytest.raises(PDFCraftError, match="out of range"):
            parse_page_ranges("15", 10)

    def test_start_greater_than_end_raises(self):
        """A range where start > end raises PDFCraftError."""
        with pytest.raises(PDFCraftError, match="start.*> end"):
            parse_page_ranges("5-3", 10)

    def test_missing_start_raises(self):
        """A range with missing start raises PDFCraftError."""
        with pytest.raises(PDFCraftError, match="missing start"):
            parse_page_ranges("-5", 10)

    def test_invalid_end_raises(self):
        """A range with non-integer end raises PDFCraftError."""
        with pytest.raises(PDFCraftError, match="not a valid integer"):
            parse_page_ranges("1-abc", 10)

    def test_page_zero_raises(self):
        """Page 0 is out of range (1-based)."""
        with pytest.raises(PDFCraftError, match="out of range"):
            parse_page_ranges("0", 10)

    def test_full_range(self):
        """The full document range works."""
        result = parse_page_ranges("1-10", 10)
        assert result == [(0, 9)]

    def test_whitespace_handling(self):
        """Whitespace around commas and values is handled."""
        result = parse_page_ranges(" 1 - 3 , 5 , 7 - 10 ", 10)
        assert result == [(0, 2), (4, 4), (6, 9)]
