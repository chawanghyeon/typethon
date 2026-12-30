def names(xs: list[str]) -> str:
    return ", ".join(dict.fromkeys(xs)) or "-"


def main() -> None:
    xs = ["b", "a", "b"]
    for x in dict.fromkeys(xs):
        print(x)
    print(names(xs), names([]))
    print({s: i for i, s in enumerate(dict.fromkeys(xs))}, sorted(dict.fromkeys(xs)), tuple(dict.fromkeys(xs)))
    print([x + "!" for x in dict.fromkeys(xs)], len(dict.fromkeys(xs)), set(dict.fromkeys(xs)) == {"a", "b"})
    print("a" in dict.fromkeys(xs), *dict.fromkeys(xs), [*dict.fromkeys(xs)], max(dict.fromkeys(xs)))
    ys: list[str] = []
    ys.extend(list(dict.fromkeys(xs)))
    print(ys, list(zip(dict.fromkeys(xs), [1, 2], strict=True)), next(iter(dict.fromkeys(xs))))


if __name__ == "__main__":
    main()
