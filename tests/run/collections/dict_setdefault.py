from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Shape:
    size: int


@dataclass
class Square(Shape):
    pass


@dataclass
class Index:
    words: dict[str, list[int]]

    def add(self, word: str) -> int:
        return len(self.words) + len(word)


def seen(text: str) -> str:
    print("default", text)
    return text


def main() -> None:
    groups: dict[int, list[str]] = {}
    for w in "the quick brown fox jumps over the lazy dog".split():
        groups.setdefault(len(w), []).append(w)
    print(groups)

    counts = {"a": 1}
    print(counts.setdefault("a", 5), counts.setdefault("b", 7) + 1)
    counts.setdefault("c", len(counts))
    n = counts.setdefault("d", counts["a"])
    print(counts, n)

    names = {1: "x" * 20}
    first = names.setdefault(1, seen("y" * 20))
    print(first)
    second = names.setdefault(2, seen("z" * 20))
    print(second, names)

    bucket = groups.setdefault(9, ["new"])
    bucket.append("more")
    bucket = groups.setdefault(3, [])
    bucket.append("end")
    print(groups)

    nested: dict[str, dict[str, list[int]]] = {}
    for i in range(6):
        nested.setdefault("ab"[i % 2], {}).setdefault("xyz"[i % 3], []).append(i)
    nested.setdefault("a", {})["w"] = [9]
    print(nested)

    many: dict[int, list[int]] = {}
    for i in range(40):
        many.setdefault(i, [i]).append(i + 1)
        if i % 3 == 0:
            many.pop(i)
    print(many)

    index = Index({})
    for i, word in enumerate(["a", "b", "a"]):
        index.words.setdefault(word, []).append(i)
    print(index, index.add("abc"))

    shapes: dict[str, Shape] = {}
    shapes.setdefault("s", Square(2)).size += 1
    print(shapes, isinstance(shapes["s"], Square))

    def note(k: int, table: dict[int, int]) -> int:
        return len(table) + k

    limit = 3
    table: dict[int, int] = {}
    table.setdefault(limit, note(limit, table))
    print([table.setdefault(k, k * limit) for k in range(5)])
    print(table)


if __name__ == "__main__":
    main()
