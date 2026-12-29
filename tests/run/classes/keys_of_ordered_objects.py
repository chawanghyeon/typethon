from dataclasses import dataclass
from functools import total_ordering


@total_ordering
class Size:  # noqa: PLW1641
    def __init__(self, count: int) -> None:
        self.count: int = count
        self.tags: list[str] = ["x"]

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Size) and self.count == other.count

    def __lt__(self, other: "Size") -> bool:
        if other.count == 99:
            raise ValueError("no order")
        return self.count < other.count


@dataclass(order=True, frozen=True)
class Version:
    major: int
    minor: int

    @staticmethod
    def of(text: str) -> "Version":
        major, minor = text.split(".")
        return Version(int(major), int(minor))


def parsed(text: str) -> Size:
    return Size(int(text))


def largest(sizes: dict[str, Size]) -> str:
    return max(sizes, key=lambda name: sizes[name])


def main() -> None:
    texts = ["5", "12", "3", "12", "7"]
    print(sorted(texts, key=parsed), sorted(texts, key=lambda t: Size(-int(t)), reverse=True))
    print(max(texts, key=parsed), min(texts, key=parsed))
    texts.sort(key=parsed)
    print(texts)
    sizes = {"a": Size(3), "b": Size(9), "c": Size(9)}
    print(largest(sizes), sorted(sizes, key=lambda n: sizes[n]), min(sizes, key=lambda n: sizes[n]))
    pairs = [("x", Size(4)), ("y", Size(1))]
    print([n for n, _ in sorted(pairs, key=lambda p: p[1])])
    releases = ["1.10", "1.9", "0.12"]
    print(sorted(releases, key=Version.of), max(releases, key=Version.of))
    releases.sort(key=Version.of, reverse=True)
    print(releases, sorted([p[0] for p in pairs], key=lambda n: Size(len(n))))
    try:
        print(sorted(["99", "1", "2"], key=parsed))
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
