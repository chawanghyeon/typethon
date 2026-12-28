from collections import namedtuple, OrderedDict as Ordered

Point = namedtuple("Point", ["x", "y"])


def main() -> None:
    seen: Ordered[str, int] = Ordered()
    p = Point(3, 4)
    seen["b"] = p.x
    seen["a"] = p.y
    print(p, list(seen.items()))


if __name__ == "__main__":
    main()
