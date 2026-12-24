from dataclasses import dataclass


@dataclass(frozen=True)
class Point:
    x: int
    y: bool

    def key(self) -> int:
        return hash((self.x, self.y))


def main() -> None:
    print(hash((1, 2)), hash((1, (2, 3), 4)), hash((True, 2)))
    print(Point(1, True).key() == hash((1, True)), hash(tuple([1, 2, 3])), hash(frozenset({1, 2})))
    print(hash("a") == hash("a"), hash(b"a") == hash(b"a"), hash(("a", 1)) == hash(("a", 1)))


if __name__ == "__main__":
    main()
