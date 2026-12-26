class Counter:
    def __init__(self, n: int) -> None:
        self.n: int = n
        self.last: int = 0
        self.seen: list[int] = []

        def put(k: int) -> None:
            self.last = k
            self.n += k
            self.seen.append(k)

        put(5)
        put(6)


class Reader:
    def __init__(self, n: int) -> None:
        self.n: int = n

        def get() -> int:
            return self.n

        def deep(k: int) -> int:
            def store() -> None:
                self.n = k

            store()
            return get()

        self.n = 7
        print(get(), deep(9))
        if n > 1:
            return None
        self.n = 0


class Whole:
    def __init__(self, n: int) -> None:
        self.n: int = n
        self.shown()

        def twice(k: int) -> int:
            return k * 2

        self.n = twice(self.n)
        if n > 3:
            return
        self.n += 1

    def shown(self) -> None:
        print("n is", self.n)


def main() -> None:
    counter = Counter(1)
    print(counter.n, counter.last, counter.seen)
    print(Reader(1).n, Reader(2).n)
    print(Whole(1).n, Whole(4).n)


if __name__ == "__main__":
    main()
