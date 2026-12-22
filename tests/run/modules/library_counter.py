from collections import Counter


def built_from_items() -> None:
    letters = Counter("mississippi")
    print(letters, letters.most_common(2), letters.total())
    words = Counter("the quick the lazy the end".split())
    print(words, words["the"], words["none"], "none" in words, len(words))
    print(Counter((1, 2, 2, 3, 3, 3)), Counter(x % 3 for x in range(10)))
    unique = {5, 6}
    print(Counter(unique), Counter([(1, 2), (1, 2), (3, 4)]))
    nothing: Counter[str] = Counter()
    print(nothing, len(nothing), bool(nothing), bool(letters))


def built_from_mappings() -> None:
    print(Counter({"a": 3, "b": 1}), Counter(red=2, blue=5), Counter(a=-2, b=3))
    base: dict[str, int] = {"x": 2, "y": 5, "z": 0}
    held = Counter(base)
    base["x"] = 100
    print(held, base)
    copied = Counter(held)
    copied["x"] += 1
    print(copied, held, copied == held)


def ties_and_order() -> None:
    ties = Counter("abcabcab")
    print(ties.most_common(), ties.most_common(1), ties.most_common(0), ties.most_common(10))
    print(Counter("ba").most_common(), Counter("ba"))
    print(list(ties.elements()), list(ties.keys()), list(ties.values()), list(ties.items()))
    for key in ties:
        print(key, ties[key])


def changes() -> None:
    c = Counter("hello")
    c.update("world")
    c.update({"h": 10, "z": 1})
    other = Counter("lol")
    c.update(other)
    print(c)
    c.subtract("ll")
    c.subtract({"o": 5})
    c.subtract(other)
    print(c, c.total())
    c["q"] = 7
    c["h"] += 1
    del c["q"]
    del c["missing"]
    print(c["missing"], "missing" in c, c.get("h"), c.get("missing"))
    print(c.pop("z"), len(c))
    c.clear()
    print(c)


def arithmetic() -> None:
    a = Counter(a=3, b=1, c=-1)
    b = Counter(a=1, b=4, d=2)
    print(a + b, a - b, a & b, a | b)
    print(+a, -a, +b, -b)
    print(a == b, a == a, a != b, Counter(a=1, b=0) == Counter(a=1))
    total = a + b
    total = total - Counter(a=100)
    print(total, a, b)


def words_of_objects() -> None:
    pairs = Counter([("x", 1), ("y", 2), ("x", 1)])
    for pair, n in pairs.items():
        print(pair[0], pair[1], n)
    nested: Counter[str] = Counter()
    for word in "a b a c b a".split():
        nested[word] += 1
    print(nested, sum(nested.values()), list(nested.values()))


def main() -> None:
    built_from_items()
    built_from_mappings()
    ties_and_order()
    changes()
    arithmetic()
    words_of_objects()


if __name__ == "__main__":
    main()
