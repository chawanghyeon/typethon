class Account:
    def __init__(self, name: str) -> None:
        self.name = name


def find(name: str, known: list[str]):
    if name in known:
        return Account(name)


def first_even(xs: list[int]):
    for x in xs:
        if x % 2 == 0:
            return x


def main() -> None:
    names = ["ann", "bob"]
    found = find("ann", names)
    if found is not None:
        print(found.name)
    print(find("zed", names) is None)
    print(first_even([1, 3, 4, 5]))
    print(first_even([1, 3]))


if __name__ == "__main__":
    main()
