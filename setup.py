"""
PDFCraft - Setup script for installation.

This setup.py provides backward-compatible installation support
alongside the modern pyproject.toml configuration.
"""

from setuptools import setup, find_packages

setup(
    name="pdfcraft",
    version="1.0.0",
    description="A lightweight local PDF toolbox for merging, splitting, "
                "compressing, watermarking, encrypting, and more.",
    long_description=open("README.md", encoding="utf-8").read()
    if __import__("os").path.exists("README.md") else "",
    long_description_content_type="text/markdown",
    author="PDFCraft Contributors",
    author_email="pdfcraft@example.com",
    license="MIT",
    url="https://github.com/pdfcraft/pdfcraft",
    python_requires=">=3.8",
    packages=find_packages(),
    include_package_data=True,
    install_requires=[
        "PyMuPDF>=1.23.0",
        "click>=8.0",
        "rich>=13.0",
        "prompt_toolkit>=3.0",
    ],
    extras_require={
        "gui": ["tkinter"],
        "dev": [
            "pytest>=7.0",
            "pytest-cov>=4.0",
            "flake8>=6.0",
            "mypy>=1.0",
            "build>=1.0",
            "twine>=4.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "pdfcraft=pdfcraft.cli.main:cli",
        ],
    },
    classifiers=[
        "Development Status :: 4 - Beta",
        "Environment :: Console",
        "Environment :: X11 Applications :: Tk",
        "Intended Audience :: Developers",
        "Intended Audience :: End Users/Desktop",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Office/Business",
        "Topic :: Utilities",
        "Typing :: Typed",
    ],
    zip_safe=False,
)
