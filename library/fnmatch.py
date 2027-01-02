from collections.abc import Iterable

from _patterns import fits

__all__ = ["filter", "filterfalse", "fnmatch", "fnmatchcase"]
__lacks__ = {"translate": "write `fnmatchcase(name, pattern)` in place of matching with the expression"}


def fnmatchcase(name: str, pat: str) -> bool:
    return fits(name, pat)


def fnmatch(name: str, pat: str) -> bool:
    return fits(name, pat)


def filter(names: Iterable[str], pat: str) -> list[str]:
    return [name for name in names if fits(name, pat)]


def filterfalse(names: Iterable[str], pat: str) -> list[str]:
    return [name for name in names if not fits(name, pat)]
