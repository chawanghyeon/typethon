from tools import Machine, Pair, Point, Tagged, label, tags


def functions(given: dict[str, int]) -> None:
    print(label("a", **given), tags("b", **given))
    try:
        print(label("a", x=1, **given))
    except TypeError as e:
        print(e)
    try:
        print(tags("b", x=1, **given))
    except TypeError as e:
        print(e)


def classes(given: dict[str, int], named: dict[str, int]) -> None:
    print(Point(**given), Machine("m", **given).send("go", **given))
    try:
        print(Point(x=1, **given))
    except TypeError as e:
        print(e)
    try:
        print(Pair(a=1, **named))
    except TypeError as e:
        print(e)
    try:
        print(Machine("m", x=1, **given).name)
    except TypeError as e:
        print(e)
    try:
        print(Machine("m").send("go", x=1, **given))
    except TypeError as e:
        print(e)


def generic(given: dict[str, int]) -> None:
    print(Tagged("a", y=1, **given).marks)
    try:
        print(Tagged("a", x=1, **given).marks)
    except TypeError as e:
        print(e)


def main() -> None:
    functions({"x": 2})
    classes({"x": 2}, {"a": 3})
    generic({"x": 2})


if __name__ == "__main__":
    main()
