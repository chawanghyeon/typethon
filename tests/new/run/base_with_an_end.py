from typing import Generic, TypeVar

from typethon import own

K = TypeVar("K")


class Counted:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __del__(self) -> None:
        print("end", self.n)


class Below(Counted):
    def __init__(self) -> None:
        super().__init__(4)
        print("made", self.n)


class Named(Generic[K]):
    def __init__(self, name: str, key: own[K]) -> None:
        self.name: str = name
        self.key: K = key

    def __del__(self) -> None:
        print("end", self.name)


class Short(Named[int]):
    def __init__(self) -> None:
        super().__init__("short", 1)
        print("made", self.name)


class Listed(Named[list[int]]):
    def __init__(self) -> None:
        super().__init__("listed", [1, 2])
        print("made", self.name, self.key)


def main() -> None:
    a = Below()
    b = Short()
    c = Listed()
    print(a.n, b.key, c.key)
    del a
    del b
    del c
    print("last")


if __name__ == "__main__":
    main()
