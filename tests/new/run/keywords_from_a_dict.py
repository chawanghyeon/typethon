from dataclasses import dataclass


@dataclass
class Box:
    wide: int
    tall: int = 2


def noted(n: int) -> int:
    print("noted", n)
    return n


def label(text: str, size: int = 1, *, tall: int = 0, **more: int) -> str:
    return f"{text} {size} {tall} {more}"


def tried(sizes: dict[str, int]) -> None:
    try:
        print(Box(**sizes))
    except TypeError as e:
        print(e)
    print(label("a", **sizes), label("b", tall=noted(3), deep=noted(4), size=noted(5)))


def main() -> None:
    tried({"wide": 1})
    tried({"tall": 1})
    tried({"wide": 1, "tall": 2})
    tried({"wide": 1, "deep": 2})
    late = " ".join(["{}", "{wide:>{tall}}", "{0!r}"][1:2])
    print(late.format(**{"wide": 3, "tall": 5}) + "|")


if __name__ == "__main__":
    main()
