class Different:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __ne__(self, other: "Different") -> bool:
        return self.n != other.n


class Buffer:
    def __init__(self, data: bytes) -> None:
        self.data: bytes = data

    def __index__(self) -> int:
        return len(self.data)


class Countdown:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __next__(self) -> int:
        self.n -= 1
        return self.n


class Lazy:
    def __init__(self) -> None:
        self.n: int = 0

    def __getattr__(self, name: str) -> int:
        return len(name)


class Odd:
    def __init__(self) -> None:
        self.n: int = 0

    def __odd__(self) -> int:
        return self.n


def main() -> None:
    print(Different(1).n, Buffer(b"a").data, Countdown(1).n, Lazy().n, Odd().n)


if __name__ == "__main__":
    main()
