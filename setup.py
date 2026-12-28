"""Setuptools compatibility shim for editable and source builds.

All package metadata and entry points are declared in ``pyproject.toml``.
"""

from setuptools import setup

if __name__ == "__main__":
    setup()
