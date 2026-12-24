"""A tool that knows its version."""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _version

try:
    __version__ = _version("no-such-package-at-all")
except PackageNotFoundError:
    __version__ = "0.0.0"

__all__ = ["__version__"]
