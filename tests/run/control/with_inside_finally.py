from collections.abc import Generator
from contextlib import contextmanager
from typing import Self


class Part:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> Self:
        print("enter", self.name)
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        print("exit", self.name, exc_type is None)


@contextmanager
def step(name: str) -> Generator[None]:
    print("start", name)
    yield
    print("stop", name)


def closes(names: list[str], bad: bool) -> None:
    try:
        if bad:
            raise ValueError("bad")
        print("fine")
    finally:
        for name in names:
            with Part(name), step(name):
                if name == "a":
                    continue
                if name == "c":
                    break
                print("close", name)
        print("closed")


def main() -> None:
    closes(["a", "b", "c", "d"], False)
    try:
        closes(["a", "b", "c", "d"], True)
    except ValueError as e:
        print("caught", e)


if __name__ == "__main__":
    main()
