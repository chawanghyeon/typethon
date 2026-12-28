class Basket:
    def __init__(self, items: list[str]) -> None:
        self.items: list[str] = list(items)

    def __add__(self, other: "Basket") -> "Basket":
        return Basket([*self.items, *other.items])


class Counted(Basket):
    def __iadd__(self, other: "Counted") -> "Counted":
        return Counted([*self.items, *other.items, f"({len(other.items)} more)"])


class Total:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __add__(self, k: int) -> "Total":
        return Total(self.n + k)

    def __iadd__(self, k: int) -> "Total":
        return Total(self.n + k + 1)


def main() -> None:
    a = Counted(["pear"])
    a += Counted(["fig", "plum"])
    t = Total(1)
    t += 2
    print("+".join(a.items), t.n)


if __name__ == "__main__":
    main()
