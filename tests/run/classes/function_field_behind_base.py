from collections.abc import Callable


class Enc:
    def __init__(self, hook: Callable[[int], int] | None = None) -> None:
        self.hook: Callable[[int], int] | None = hook

    def run(self, n: int) -> int:
        if self.hook is None:
            return n
        return self.hook(n)


class More(Enc):
    def run(self, n: int) -> int:
        return n + 1


def use(e: Enc) -> int:
    return e.run(3)


def main() -> None:
    print(use(Enc()), use(More()))


if __name__ == "__main__":
    main()
