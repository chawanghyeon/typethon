import tempfile
from typing import IO, Generic, TypeVar

from typethon import inout, own

T = TypeVar("T", str, bytes)


class Kept(Generic[T]):
    def __init__(self, file: own[IO[T] | None]) -> None:
        self.file: IO[T] | None = file


def size(of: str | list[str] | None, names: dict[str, str] | None = None, *, by: int = 1) -> int:
    return (0 if of is None else len(of) * by) + (0 if names is None else len(names))


def first(of: inout[Kept[T]]) -> T | None:
    return None if of.file is None else of.file.readline()


def main() -> None:
    words = ["a", "b"]
    names = {"k": "v"}
    print(size(names=names, of=words), size(by=3, names=names, of=words), size(by=2, of=words))
    print(words, names)
    with tempfile.TemporaryDirectory() as folder:
        path = f"{folder}/x"
        with open(path, "w") as out:
            out.write("one\ntwo\n")
        text, block = Kept(open(path)), Kept(open(path, "rb"))
        print(first(text), first(block))


if __name__ == "__main__":
    main()
