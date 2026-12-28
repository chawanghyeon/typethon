from __future__ import annotations

from typethon.libraries.pathlib.patterns.definitions import matched, tokens_of, wild


def fnmatchcase(name: str, pat: str) -> bool:
    return wild(name, pat)


def fnmatch(name: str, pat: str) -> bool:
    return wild(name, pat)


def filter(names: list[str], pat: str) -> list[str]:
    tokens = tokens_of(pat)
    return [name for name in names if matched(tokens, name)]


__all__ = ["filter", "fnmatch", "fnmatchcase"]
