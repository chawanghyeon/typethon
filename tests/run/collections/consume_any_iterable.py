from collections.abc import Iterable


def total(d: dict[int, str]) -> int:
    return sum(d) + len(sorted(d))


def spread(xs: Iterable[int]) -> int:
    return max(xs, default=0) - min(xs, default=0) + sum(xs)


def main() -> None:
    d = {3: "a", 1: "b"}
    words = {"x": 1, "yy": 2}
    s = "cab"
    st = {5, 2}
    flags = {True: 1, False: 2}
    print(sum(d), sum(d, 10), min(d), max(d), sorted(d), sorted(d, reverse=True), total(d))
    print(min(s), max(s), sorted(s), "-".join(s), "-".join(words), set(d) == {1, 3})
    print(sum(st), min(st), sorted(st), "-".join({"q"}), any(flags), all(flags))
    print(min(words, key=len), max(s, key=lambda c: c != "a"), sorted(words, key=lambda w: -len(w)))
    print(max(d, default=0), min(s, default="z"), max(words, default=""))
    print(spread(d), spread(st), spread([4, 9]), spread((1, 2)), spread({7: "x"}))
    print(sorted({"b": 1, "a": 2}), sorted("hello"), min("q"), sorted(words, key=lambda k: words[k]))
    print(sorted(c for c in s), set("aba") == set({"a": 1, "b": 2}))


if __name__ == "__main__":
    main()
