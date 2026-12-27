from dataclasses import dataclass
from typing import TypeVar

from typethon.codegen.exports import exported_names
from typethon.middle.program import Program

T = TypeVar("T")


@dataclass
class Shelf:
    prog: Program
    name: str

    def at(self, name: str) -> str:
        return "m"

    def home(self, name: str) -> str:
        return self.name

    def shows(self, name: str) -> bool:
        return bool(exported_names(self.prog, [name]))

    def grouped(self, given: list[tuple[str, T]]) -> list[tuple[str, list[T]]]:
        found: dict[str, list[T]] = {}
        for name, held in given:
            found.setdefault(self.at(name), []).append(held)
        return list(found.items())
