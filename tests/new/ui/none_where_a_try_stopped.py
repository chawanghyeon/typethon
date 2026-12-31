def boom(n: int) -> int:
    if n > 0:
        raise ValueError("no")
    return n


def one(n: int) -> str:
    x: str | None = "a" * 3
    try:
        x = None
        boom(n)
        x = "b" * 3
    except ValueError:
        return x.upper()
    return x


def two(n: int) -> str:
    x: str | None = None
    try:
        boom(n)
        x = "b" * 3
    finally:
        print(x.upper())
    return x


class Quiet:
    def __enter__(self) -> None:
        pass

    def __exit__(self, kind: object, error: object, trace: object) -> bool:
        return True


def three(n: int) -> str:
    x: str | None = "a" * 3
    with Quiet():
        x = None
        boom(n)
        x = "b" * 3
    return x.upper()


def four(count: int) -> str:
    x: str | None = "a" * 3
    for n in range(count):
        try:
            if n > 1:
                break
        finally:
            x = None
        x = "b" * 3
    return x.upper()


def main() -> None:
    print(one(0), one(1))
    print(two(0), two(1))
    print(three(0), three(1))
    print(four(0), four(3))


if __name__ == "__main__":
    main()
