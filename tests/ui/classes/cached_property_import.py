from functools import cached_property


class V:
    def __init__(self, n: int) -> None:
        self.n = n

    @cached_property
    def double(self) -> int:
        return self.n * 2


def main() -> None:
    print(V(1).double)


if __name__ == "__main__":
    main()
