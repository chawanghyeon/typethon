import os

LIMIT = 10


class Store:
    size: int
    name: str

    def __init__(self, size, name) -> None:
        self.size = size
        self.name = name

    def resize(self, size) -> None:
        self.size = size


def spread(first, second) -> str:
    return f"{first}{second}"


def by_default(pair=(1, 2.5), low=-1, limit=LIMIT) -> float:
    return pair[0] + pair[1] + low + limit


def under(folder, name) -> str:
    return os.path.join(folder, name)


def lines(path) -> int:
    with open(path) as f:
        return len(f.readlines())


def parsed(digits) -> int:
    return int(digits, 16)


def handed_on(count: int) -> str:
    return spread("n", count)


def main() -> None:
    pair = ("a", 1)
    print(spread(*pair), by_default(), handed_on(2))


if __name__ == "__main__":
    main()
