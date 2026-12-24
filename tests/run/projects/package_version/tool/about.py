"""What the tool says about itself."""

from importlib import metadata


def pytest_version() -> str:
    try:
        return metadata.version("pytest")
    except metadata.PackageNotFoundError:
        return "unknown"


def about() -> str:
    return f"{__doc__}"
