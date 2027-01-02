import os.path as path
from collections.abc import Callable
from typing import Self

from _system import FOLDER, is_kind, list_folder
from typethon import borrow, inout

__all__ = ["Row", "Walk"]

Row = tuple[str, list[str], list[str]]


def go_below(left: inout[list[tuple[str, bool]]], base: str, folders: list[str], followlinks: bool) -> None:
    for name in reversed(folders):
        inner = path.join(base, name)
        if followlinks or not path.islink(inner):
            left.append((inner, False))


class Walk:
    def __init__(
        self, top: str, topdown: bool, onerror: Callable[[OSError], None] | None, followlinks: bool, keeps_links: bool
    ) -> None:
        self.left: list[tuple[str, bool]] = [(top, False)]
        self.kept: list[Row] = []
        self.row: Row = ("", [], [])
        self.topdown: bool = topdown
        self.onerror: Callable[[OSError], None] | None = onerror
        self.followlinks: bool = followlinks
        self.keeps_links: bool = keeps_links

    def read(self: inout[Self], base: str) -> bool:
        folders: list[str] = []
        others: list[str] = []
        try:
            found = list_folder(base, "scandir")
        except OSError as e:
            tell = self.onerror
            if tell is not None:
                tell(e)
            return False
        for one in found:
            name = one[1:]
            is_unsure = one[0] == "?" or (one[0] == "l" and not self.keeps_links)
            is_folder = one[0] == "d" or (is_unsure and is_kind(path.join(base, name), FOLDER, not self.keeps_links))
            (folders if is_folder else others).append(name)
        self.row = (base, folders, others)
        return True

    def next_spot(self: inout[Self], at: int) -> int:
        if self.topdown:
            go_below(self.left, self.row[0], self.row[1], self.followlinks)
        while self.left:
            base, is_read = self.left.pop()
            if is_read:
                self.row = self.kept.pop()
                return 0
            if self.read(base):
                if self.topdown:
                    return 0
                self.left.append((base, True))
                go_below(self.left, base, self.row[1], self.followlinks)
                row, self.row = self.row, ("", [], [])
                self.kept.append(row)
        return -1

    def at_spot(self, at: int) -> borrow[Row]:
        return self.row

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> borrow[Row]:
        if self.next_spot(0) < 0:
            raise StopIteration
        return self.row
