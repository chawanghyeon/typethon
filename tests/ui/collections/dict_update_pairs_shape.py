def shared(pairs: list[tuple[str, list[int]]]) -> None:
    d = {"a": [1]}
    d.update(pairs)
    print(d)


def zipped(ks: list[str], vs: list[int]) -> None:
    d = {"a": 1}
    d.update(zip(ks, vs))
    print(d)


def items(e: dict[str, int]) -> None:
    d = {"a": 1}
    d.update(e.items())
    print(d)


def pair_types(xs: list[tuple[int, int]], ys: list[tuple[str, int, int]], zs: list[str]) -> None:
    d = {"a": 1}
    d.update(xs)
    d.update(ys)
    d.update(zs)
    d.update([("b", "c")])


def keyword_types() -> None:
    d = {1: 1}
    d.update(a=1)
    e = {"a": 1}
    e.update(b="c")
    e.update({"a": 1}, {"b": 2}, c=3)
    e.update(**{"d": 4})


def keywords_with_shared_values(pairs: list[tuple[str, list[int]]]) -> None:
    d = {"a": [1]}
    d.update({"b": [2]}, c=[3])
    d.update(pairs, c=[3])


def main() -> None:
    shared([])
    zipped([], [])
    items({})
    pair_types([], [], [])
    keyword_types()
    keywords_with_shared_values([])


if __name__ == "__main__":
    main()
