# Contributing to PDFCraft

Thank you for your interest in contributing to PDFCraft! This guide will help you get started with the development environment and understand our contribution process.

## Table of Contents

- [Development Environment Setup](#development-environment-setup)
- [Code Style Guidelines](#code-style-guidelines)
- [Running Tests](#running-tests)
- [Submitting a Pull Request](#submitting-a-pull-request)
- [Reporting Issues](#reporting-issues)

## Development Environment Setup

### Prerequisites

- Python 3.8 or higher
- pip (Python package manager)
- Git

### Steps

1. **Fork and clone the repository:**

   ```bash
   git clone https://github.com/your-username/pdfcraft.git
   cd pdfcraft
   ```

2. **Create a virtual environment:**

   ```bash
   python -m venv .venv
   source .venv/bin/activate   # Linux / macOS
   # or
   .venv\Scripts\activate      # Windows
   ```

3. **Install the package in editable mode with dev dependencies:**

   ```bash
   pip install -e ".[dev]"
   ```

   Alternatively, you can use the Makefile:

   ```bash
   make dev
   ```

4. **Verify the installation:**

   ```bash
   pdfcraft --version
   pdfcraft --help
   ```

## Code Style Guidelines

We follow PEP 8 conventions with the following specifics:

### Formatting

- Use **4 spaces** for indentation (no tabs).
- Maximum line length: **88 characters** (Black default).
- Use **double quotes** for strings.
- Add **two blank lines** before top-level functions and classes.
- Add **one blank line** before methods inside a class.

### Type Hints

- All public functions and methods should have type hints.
- Use `from __future__ import annotations` for forward references when needed.
- Use `Optional`, `Union`, `List`, `Dict` from `typing` for Python 3.8 compatibility.

### Docstrings

- Use **Google-style docstrings** for all public modules, classes, and functions.
- Include a brief description, argument list, return value, and raised exceptions.

Example:

```python
def merge_pdfs(
    self,
    file_list: List[Union[str, Path]],
    output_path: Union[str, Path],
) -> str:
    """Merge multiple PDF files into a single document.

    Args:
        file_list: List of PDF file paths to merge.
        output_path: Path for the merged output PDF.

    Returns:
        Absolute path to the merged PDF file.

    Raises:
        PDFFileError: If any input file is invalid.
        ValueError: If file_list is empty.
    """
```

### Imports

- Group imports in the following order:
  1. Standard library imports
  2. Third-party imports
  3. Local application imports
- Separate each group with a blank line.
- Use absolute imports (no relative imports).

### Naming Conventions

- **Functions and methods:** `snake_case`
- **Classes:** `PascalCase`
- **Constants:** `UPPER_SNAKE_CASE`
- **Private methods:** `_leading_underscore`

### Linting

Run the linter before committing:

```bash
make lint
# or
flake8 pdfcraft/
```

## Running Tests

We use `pytest` as our test framework.

### Run all tests:

```bash
make test
# or
pytest tests/ -v
```

### Run a specific test file:

```bash
pytest tests/test_engine.py -v
```

### Run a specific test class or function:

```bash
pytest tests/test_engine.py::TestMerge::test_merge_two_pdfs -v
```

### Run with coverage report:

```bash
pytest tests/ -v --cov=pdfcraft --cov-report=term-missing
```

## Submitting a Pull Request

1. **Create a feature branch:**

   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Make your changes** and write/update tests as needed.

3. **Run the full test suite** to ensure nothing is broken:

   ```bash
   make test
   make lint
   ```

4. **Commit your changes** using [Conventional Commits](https://www.conventionalcommits.org/) format:

   ```
   feat: add PDF page reordering feature
   fix: resolve merge issue with encrypted PDFs
   docs: update CLI help text
   test: add tests for watermark positioning
   refactor: simplify page range parsing logic
   ```

5. **Push to your fork:**

   ```bash
   git push origin feature/your-feature-name
   ```

6. **Open a Pull Request** against the `main` branch.

7. **Describe your changes** in the PR description:
   - What problem does this PR solve?
   - What changes were made?
   - How was it tested?
   - Are there any breaking changes?

## Reporting Issues

When reporting a bug or requesting a feature, please use the GitHub issue tracker and include the following information:

### Bug Report Template

```markdown
**Description:**
A clear description of the bug.

**Steps to Reproduce:**
1. Step one
2. Step two
3. ...

**Expected Behavior:**
What you expected to happen.

**Actual Behavior:**
What actually happened.

**Environment:**
- OS: [e.g., Ubuntu 22.04, Windows 11, macOS 14]
- Python version: [e.g., 3.10.12]
- PDFCraft version: [e.g., 1.0.0]
- Installation method: [e.g., pip, source]

**Additional Context:**
Any other context, screenshots, or log output that may help.
```

### Feature Request Template

```markdown
**Description:**
A clear description of the feature you would like.

**Use Case:**
Why do you need this feature? How would you use it?

**Proposed Solution (optional):**
Any ideas on how this could be implemented.

**Additional Context:**
Any other relevant information.
```

Thank you for contributing to PDFCraft!
