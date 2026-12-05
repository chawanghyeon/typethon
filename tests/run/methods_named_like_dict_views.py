from dataclasses import dataclass


@dataclass
class Bag:
    n: int

    def values(self) -> list[int]:
        return [self.n, self.n + 1]

    def keys(self) -> list[str]:
        return ["a", "b"]

    def items(self) -> list[tuple[str, int]]:
        return [("a", self.n)]


def main() -> None:
    b = Bag(2)
    print(b.values(), b.keys(), b.items())
    for v in b.values():
        print(v)
    for k in b.keys():
        print(k)
    for name, n in b.items():
        print(name, n)


if __name__ == "__main__":
    main()
