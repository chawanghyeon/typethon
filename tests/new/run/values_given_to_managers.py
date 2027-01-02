from collections.abc import Iterator
from contextlib import closing, contextmanager


class Loud:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("del", self.name)


def each(one: Loud) -> Iterator[int]:
    for i in range(2):
        print(one.name)
        yield i


@contextmanager
def held(one: Loud) -> Iterator[None]:
    print("in", one.name)
    yield
    print("out", one.name)


class Door(Loud):
    def close(self) -> None:
        print("close", self.name)


def given() -> int:
    for i in each(Loud("f")):
        return i
    return 3


def main() -> None:
    for i in each(Loud("a")):
        print(i)
    print("after for")
    with held(Loud("b")):
        print("with")
    print("after with")
    for name in ["c", "d", "e"]:
        with held(Loud(name)):
            if name == "c":
                continue
            if name == "d":
                break
        print("never")
    print("after loop")
    with closing(Door("k")) as kept:
        print("with", kept.name)
    print("after kept")
    print(given())
    try:
        with held(Loud("g")):
            raise ValueError("x")
    except ValueError as error:
        print(error)
    print("end")


if __name__ == "__main__":
    main()
