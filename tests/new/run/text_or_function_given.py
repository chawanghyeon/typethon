from collections.abc import Callable


class H:
    def __init__(self, n: int) -> None:
        self.n: int = n


def sha(data: bytes = b"", *, used: bool = True) -> H:
    return H(len(data))


def told(mod: str | Callable[[], H]) -> int:
    if isinstance(mod, str):
        return len(mod)
    return mod().n


def main() -> None:
    print(told("ab"), told(sha), told(lambda: H(3)))


if __name__ == "__main__":
    main()
