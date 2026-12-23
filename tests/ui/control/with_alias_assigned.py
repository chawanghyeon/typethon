from typing import Self


class Guard:
    def __init__(self) -> None:
        self.n: int = 0

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        print("out")


def main() -> None:
    with Guard() as g:
        g = Guard()
        print(g.n)


if __name__ == "__main__":
    main()
