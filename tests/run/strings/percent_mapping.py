def label(name: str) -> str:
    print("label", name)
    return name.upper()


def table(rows: list[tuple[str, int]], wide: int) -> list[str]:
    return ["%*s|%-*d|" % (wide, name, wide, count) for name, count in rows]


def main() -> None:
    names = {"prog": "tool", "who": "ann"}
    counts = {"n": 3, "limit": -12}
    print("%(prog)s: hello %(who)s, again %(who)-5s." % names)
    print("%(n)05d of %(limit)5d%%, %(n)x" % counts)
    print("%(a)s and %(b).2f" % {"a": label("x"), "b": 2.5})
    print("%(b)r %(a)d" % {"a": 1, "b": "text"})
    try:
        print("%(missing)s" % names)
    except KeyError as err:
        print("KeyError", err)
    for size in (6, 0, -6):
        print("[%*d] [%0*d] [%+*d] [%-*d] [%*s]" % (size, -42, size, -42, size, 42, size, 42, size, "ab"))
    places = 3
    print("%.*f %*.*f %.*f" % (places, 3.14159, 9, places, 2.71828, -1, 2.5))
    print("%*s" % (5, label("y")))
    print(table([("a", 1), ("bcd", 22)], 4))
    print("{prog} by {who!r:>7}".format(**names))
    print("{n:04d}".format(**counts))


if __name__ == "__main__":
    main()
