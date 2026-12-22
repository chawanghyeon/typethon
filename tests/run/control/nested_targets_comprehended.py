def main() -> None:
    pairs: list[tuple[str, int]] = [("a", 1), ("b", 2)]
    for i, (name, n) in enumerate(pairs):
        print(i, name, n)
    rows: list[tuple[tuple[str, int], str]] = [(("x", 1), "u"), (("y", 2), "v")]
    for (name, n), tag in rows:
        print(name, n, tag)
    d: dict[str, tuple[int, str]] = {"k": (1, "one"), "j": (2, "two")}
    print({k: v for k, (v, _) in d.items()})
    print([w for k, (_, w) in d.items() if k != "j"])
    print(sum(v for k, (v, w) in d.items()))
    deep: list[tuple[int, tuple[str, tuple[str, int]]]] = [(1, ("p", ("q", 2))), (3, ("r", ("s", 4)))]
    for a, (b, (c, e)) in deep:
        print(a, b, c, e)
    print([(b + c, a * e) for a, (b, (c, e)) in deep])
    xs = ["m", "n"]
    letters: list[tuple[str, str]] = [("f", "g"), ("h", "i")]
    for (first, second), x in zip(letters, xs, strict=False):
        print(first, second, x)
    print(pairs, rows, d)


if __name__ == "__main__":
    main()
