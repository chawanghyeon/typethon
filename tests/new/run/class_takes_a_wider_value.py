from collections.abc import Callable


class D:
    def __init__(self, v: int | str) -> None:
        self.v: str = str(v)


def use(f: Callable[[str], D]) -> None:
    print(f("0.10").v)


def main() -> None:
    use(D)


if __name__ == "__main__":
    main()
