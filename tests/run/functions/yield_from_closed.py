from collections.abc import Generator, Iterator


def inner(name: str) -> Iterator[int]:
    try:
        yield 1
        yield 2
    finally:
        print("inner", name)


def swallowing() -> Iterator[int]:
    try:
        yield 1
    except GeneratorExit:
        print("swallowed")


def outer(name: str) -> Generator[int, None, str]:
    it = inner(name)
    try:
        yield from it
    except GeneratorExit:
        print("outer leaves")
        raise
    finally:
        print("outer", name)
    return name


def around() -> Iterator[int]:
    kept = swallowing()
    try:
        yield from kept
        print("never")
    finally:
        print("around")


def last() -> Iterator[int]:
    try:
        yield 0
    finally:
        yield from inner("late")


def tree(depth: int) -> Iterator[int]:
    try:
        yield depth
        if depth:
            yield from tree(depth - 1)
    finally:
        print("tree", depth)


def names(depth: int, prefix: str) -> Iterator[str]:
    here = prefix + "/" + str(depth)
    yield here
    if depth:
        yield from names(depth - 1, here)


def main() -> None:
    for name in names(5, "root"):
        print(name)
        if name.endswith("/2"):
            break
    for x in outer("a"):
        print(x)
        break
    for x in outer("b"):
        print(x)
    for x in around():
        print(x)
        break
    for x in tree(3):
        print(x)
        if x == 1:
            break
    print(sum(last()))


if __name__ == "__main__":
    main()
