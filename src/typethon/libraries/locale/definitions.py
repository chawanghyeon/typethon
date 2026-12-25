from __future__ import annotations

from typing import Final

LC_ALL: Final = 0
LC_COLLATE: Final = 1
LC_CTYPE: Final = 2
LC_MESSAGES: Final = 6
LC_MONETARY: Final = 3
LC_NUMERIC: Final = 4
LC_TIME: Final = 5


class Error(Exception):
    pass


def setlocale(category: int, locale: str) -> str:
    chosen = ttw__native_fs_locale_set(category, locale)
    if chosen == "":
        raise Error("unsupported locale setting")
    return chosen


def getpreferredencoding(do_setlocale: bool = True) -> str:
    return ttw__native_fs_locale_codeset()


__all__ = [
    "LC_ALL",
    "LC_COLLATE",
    "LC_CTYPE",
    "LC_MESSAGES",
    "LC_MONETARY",
    "LC_NUMERIC",
    "LC_TIME",
    "Error",
    "getpreferredencoding",
    "setlocale",
]
