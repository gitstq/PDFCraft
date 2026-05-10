.PHONY: install dev test lint clean build dist help

# Default target
help:
	@echo "PDFCraft - Available targets:"
	@echo "  install  - Install in editable mode"
	@echo "  dev      - Install with dev dependencies"
	@echo "  test     - Run tests with pytest"
	@echo "  lint     - Run flake8 linter"
	@echo "  clean    - Remove build artifacts"
	@echo "  build    - Build wheel and source distribution"
	@echo "  dist     - Build and verify distribution packages"

install:
	pip install -e .

dev:
	pip install -e ".[dev]"

test:
	pytest tests/ -v

lint:
	flake8 pdfcraft/

clean:
	rm -rf build/
	rm -rf dist/
	rm -rf *.egg-info
	rm -rf .eggs/
	rm -rf htmlcov/
	rm -rf .pytest_cache/
	rm -rf .mypy_cache/
	rm -rf output/
	rm -rf test_output/
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true

build:
	python -m build

dist: build
	twine check dist/*
