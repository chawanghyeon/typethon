from collections.abc import Generator
from contextlib import contextmanager


def skipped(texts: list[str]) -> None:
    value: int | None = None
    for text in texts:
        try:
            value = int(text)
        except ValueError:
            continue
        finally:
            print("skipped", text, value)
        print("known", value + 1)


def returned(text: str) -> str:
    name: str | None = None
    try:
        if text == "":
            return "nothing"
        name = text * 20
    finally:
        print("returned", name)
    return name.upper()


def emptied(texts: list[str]) -> None:
    held: str | None = None
    for text in texts:
        held = text * 20
        try:
            if text == "b":
                break
        finally:
            held = None if text == "b" else text
    print("emptied", held)


def nested(text: str) -> int:
    size: int | None = None
    try:
        size = len(text)
        try:
            if size > 2:
                return size
        finally:
            size = None if size > 2 else size
            print("inner", size)
    finally:
        print("outer", size)
    return -1 if size is None else size + 100


@contextmanager
def noted(name: str) -> Generator[str]:
    print("in", name)
    yield name
    print("out", name)


def managed(texts: list[str]) -> None:
    last: str | None = None
    for text in texts:
        with noted(text) as name:
            if name == "c":
                last = None
                continue
            last = name
        print("last", last.upper())
    print("end", last)


def main() -> None:
    skipped(["x", "3", "y"])
    print(returned(""), returned("ab"))
    emptied(["a", "b"])
    print(nested("ab"), nested("abc"))
    managed(["a", "c"])


if __name__ == "__main__":
    main()
