from collections.abc import Iterator

from typethon import own


class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name
        print("open", name)

    def __del__(self) -> None:
        print("del", self.name)


class Box:
    def __init__(self, guard: own[Guard]) -> None:
        self.guard: Guard = guard


def made(names: list[str]) -> Iterator[Guard]:
    for name in names:
        yield Guard(name)


def checked(name: str) -> Guard:
    if name == "":
        raise ValueError("no name")
    return Guard(name)


def boxed(name: str) -> Box:
    return Box(checked(name))


def looped() -> None:
    for g in made(["a", "b"]):
        print("use", g.name)
    print("left the loop")


def stepped() -> None:
    names = ["c"]
    items = made(names)
    first = next(items, None)
    print("first", first is not None)
    print("second", next(items, None) is not None)
    try:
        next(items)
    except StopIteration:
        print("stopped")


def paired() -> None:
    for word, g in zip(["one", "two"], made(["d"])):  # noqa: B905
        print(word, g.name)
    print("left the pairs")


def paired_strictly() -> None:
    for g, word in zip(made(["e"]), ["one"], strict=True):
        print(word, g.name)
    print("left the strict pairs")


def counted() -> None:
    for i, g in enumerate(made(["f"])):
        print(i, g.name)
    print("left the count")


def raised() -> None:
    for name in ["", "g"]:
        try:
            box = boxed(name)
            print("boxed", box.guard.name)
            del box
        except ValueError as err:
            print("caught", err)


def popped() -> None:
    stack: list[Guard] = []
    try:
        stack.pop()
    except IndexError as err:
        print("caught", err)
    table: dict[str, Guard] = {}
    try:
        table.pop("x")
    except KeyError as err:
        print("caught", err)


def main() -> None:
    looped()
    stepped()
    paired()
    paired_strictly()
    counted()
    raised()
    popped()
    print("end")


if __name__ == "__main__":
    main()
