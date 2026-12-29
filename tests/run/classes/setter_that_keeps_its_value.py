import copy
from typing import Any, Self

from typethon import inout, own


class Tag:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Box:
    def __init__(self) -> None:
        self._value: Any = None
        self._names: list[str] = []
        self._tag: Tag | None = None
        self.changes: int = 0

    @property
    def value(self) -> Any:  # noqa: ANN401
        return copy.deepcopy(self._value)

    @value.setter
    def value(self: inout[Self], val: own[Any]) -> None:
        if val != self._value:
            self._value = val
            self.changes += 1

    @property
    def names(self) -> int:
        return len(self._names)

    def shown(self) -> str:
        return ",".join(self._names)

    @property
    def tag(self) -> list[str]:
        return [] if self._tag is None else [self._tag.name]

    @tag.setter
    def tag(self: inout[Self], names: own[list[str]]) -> None:
        names.append("end")
        self._tag = Tag("/".join(names))
        self._names = names


def main() -> None:
    box = Box()
    box.value = {"a": [1]}
    box.value = {"a": [1]}
    box.value = [2, "x"]
    parts = ["x", "y"]
    box.tag = parts
    print(box.value, box.changes, box.names, box.shown(), box.tag)
    box.tag = ["z"]
    print(box.shown(), box.tag)


if __name__ == "__main__":
    main()
