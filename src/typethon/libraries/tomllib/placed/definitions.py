from __future__ import annotations

from typing import NoReturn

from typethon.libraries.tomllib.definitions import loads, where


class TOMLDecodeError(ValueError):
    def __init__(self, msg: str, doc: str, pos: int) -> None:
        super().__init__(f"{msg} (at {where(doc, pos)})")
        self.msg: str = msg
        self.doc: str = doc
        self.pos: int = pos
        self.lineno: int = doc.count("\n", 0, pos) + 1
        self.colno: int = pos - doc.rfind("\n", 0, pos)


def fail(src: str, pos: int, msg: str) -> NoReturn:
    raise TOMLDecodeError(msg, src, pos)


__all__ = ["TOMLDecodeError", "loads"]
