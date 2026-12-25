from typing import Self


class C:
    def __enter__(self) -> Self:
        print("in")
        return self

    def __exit__(self, *args: object) -> None:
        print("out")


class D:
    def __enter__(self) -> "D":
        print("in")
        return self

    def __exit__(self, *exc: object) -> None:
        print("out")


class F:
    def __enter__(self) -> "F":
        return self

    def __exit__(self, *exc: object) -> bool:
        print("out", exc[0] is None)
        return False


def main() -> None:
    with C():
        print("body")
    with D():
        print("body")
    try:
        with F():
            raise ValueError("a")
    except ValueError:
        print("caught")


if __name__ == "__main__":
    main()
