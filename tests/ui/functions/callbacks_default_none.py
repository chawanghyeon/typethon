class Counter:
    def __init__(self, on_change=None) -> None:
        self.on_change = on_change
        self.count: int = 0

    def add(self, n: int) -> int:
        if self.on_change is not None:
            self.on_change(n)
        return self.count + n


class Store:
    def __init__(self, refresh=None) -> None:
        self.refresh = refresh

    def load(self, name: str) -> str:
        if self.refresh:
            self.refresh(name)
        return name


def each(count: int, done=None) -> int:
    for i in range(count):
        if done is not None:
            done(i)
    return count


def shout(name: str) -> None:
    print(name.upper())


def main() -> None:
    print(Counter().add(2))
    print(Store(shout).load("a"))
    print(Store().load("b"))
    print(each(3))


if __name__ == "__main__":
    main()
