import copy
from dataclasses import dataclass

from typethon import inout


@dataclass
class Index:
    name: str
    pages: dict[str, list[int]]


def count_words(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for w in text.split():
        counts[w] = counts.get(w, 0) + 1
    return counts


def add_page(ix: inout[Index], word: str, page: int) -> None:
    if word not in ix.pages:
        ix.pages[word] = []
    ix.pages[word].append(page)


def total(counts: dict[str, int]) -> int:
    n = 0
    for v in counts.values():
        n += v
    return n


def main() -> None:
    counts = count_words("the cat and the hat and the bat")
    print(counts, len(counts), total(counts))
    print(counts["the"], "cat" in counts, "dog" in counts, "dog" not in counts)
    for w in counts:
        counts[w] *= 10
    print(counts)
    for k in counts.keys():
        print(k, counts[k])
    print(counts.pop("and"), counts)
    del counts["cat"]
    print(counts, counts.get("cat", -1))
    counts["cat"] = 7
    counts["the"] = 1
    print(counts)
    squares = {1: 1, 2: 4, 3: 9}
    squares[-4] = 16
    print(squares, squares[2] + squares[-4])
    flags: dict[bool, str] = {True: "yes"}
    flags[False] = "no"
    flags[True] = "YES"
    print(flags, flags[1 > 2])
    ix = Index("book", {})
    add_page(ix, "ownership", 3)
    add_page(ix, "borrow", 5)
    add_page(ix, "ownership", 9)
    print(ix.name, ix.pages)
    first = ix.pages["ownership"]
    print(first, len(first))
    for pages in ix.pages.values():
        pages.append(0)
    print(ix.pages)
    clone = copy.deepcopy(ix.pages)
    clone["new"] = [1]
    print(len(clone), len(ix.pages))
    nested: dict[str, dict[str, int]] = {"a": {"x": 1}}
    nested["a"]["y"] = 2
    nested["b"] = {}
    print(nested)
    many: dict[int, int] = {}
    for i in range(1000):
        many[i * 7919 % 1009] = i
    for i in range(0, 1000, 3):
        if i in many:
            del many[i]  # noqa: RUF051
    print(len(many), many[1], many.get(3, -1))
    words = ["b", "a", "c"]
    order: dict[str, int] = {}
    for w in words:
        order[w] = len(order)
    order["a"], order["c"] = order["c"], order["a"]
    print(order)


if __name__ == "__main__":
    main()
