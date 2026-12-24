def missing() -> None:
    print("%(name)s %(size)d" % {"name": "a"})


def mixed(values: dict[str, str]) -> None:
    print("%(name)s %s" % values)


def star_and_name(values: dict[str, int]) -> None:
    print("%(size)*d" % values)


def width_worked_out(n: int) -> None:
    print("%*d" % (n + 1, n))


def of_a_call() -> None:
    print("%(name)s" % dict([("name", "a")]))


def main() -> None:
    missing()
    mixed({"name": "a"})
    star_and_name({"size": 1})
    width_worked_out(1)
    of_a_call()


if __name__ == "__main__":
    main()
