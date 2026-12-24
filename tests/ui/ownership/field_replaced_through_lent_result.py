from typethon import borrow
from typethon import own
class Inner:
    def __init__(self, names: own[list[str]]) -> None:
        self.names: list[str] = names


class Outer:
    def __init__(self) -> None:
        self.inner: Inner = Inner(["a", "b"])

    def get(self) -> borrow[Inner]:
        return self.inner


OUTER = Outer()


def replace() -> None:
    global OUTER
    OUTER.get().names = ["c"]


def replace_own() -> None:
    outer = Outer()
    names = outer.get().names
    outer.get().names = ["c"]
    print(names)


def main() -> None:
    replace_own()
    for name in OUTER.inner.names:
        replace()
        print(name)


if __name__ == "__main__":
    main()
