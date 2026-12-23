from __future__ import annotations

PYTHON_VERSION: str = ""


def system() -> str:
    return ttw__native_fs_uname(0)


def node() -> str:
    return ttw__native_fs_uname(1)


def release() -> str:
    return ttw__native_fs_uname(2)


def version() -> str:
    return ttw__native_fs_uname(3)


def machine() -> str:
    return ttw__native_fs_uname(4)


def python_version() -> str:
    return PYTHON_VERSION


def python_implementation() -> str:
    return "CPython"


__all__ = ["machine", "node", "python_implementation", "python_version", "release", "system", "version"]
