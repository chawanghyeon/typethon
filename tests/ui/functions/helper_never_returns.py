import sys


def fail(message: str) -> None:
    print(message)
    sys.exit(1)


def usage(name: str) -> None:
    fail("usage: " + name)


def load(name: str) -> int:
    if name != "":
        return len(name)
    usage("load NAME")


def pick(kind: str) -> int:
    if kind == "a":
        size = 1
    else:
        fail("no kind " + kind)
    return size


def grow(n: int | None) -> int:
    if n is None:
        fail("no number")
    return n + 1


def main() -> None:
    print(load("ab"), pick("a"), grow(2))


if __name__ == "__main__":
    main()
