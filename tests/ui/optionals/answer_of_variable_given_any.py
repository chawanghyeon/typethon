import json
from typing import Any


class Reader:
    def __init__(self) -> None:
        self.value: str = ""

    def read(self, text: str) -> None:
        self.value = json.loads(text)

    def shown(self) -> str:
        if self.value is None:
            return "nothing"
        return self.value


def load(text: str) -> Any:
    return json.loads(text)


def chosen(text: str) -> str:
    for name, target in [("a", "first"), ("b", "second")]:
        print(name, target)
    target = load(text)
    if not isinstance(target, str):
        return "not a text"
    return target


def named(text: str) -> str:
    name = "nobody"
    print(name)
    name = load(text)
    if name is None:
        return "no name"
    return str(name)


def written(text: str) -> str:
    size: str = load(text)
    if isinstance(size, str):
        return size
    return "not a text"


def main() -> None:
    reader = Reader()
    reader.read('"c"')
    print(reader.shown())
    print(chosen('"x"'), chosen("3"), named('"ann"'), named("null"), written('"w"'))


if __name__ == "__main__":
    main()
