def no_value(xs: list[str]) -> None:
    d = dict.fromkeys(xs)
    print(d)


def shared_values(xs: list[str]) -> None:
    a = dict.fromkeys(xs, [])
    b = dict.fromkeys(xs, {})
    c = dict.fromkeys(xs, {1})
    d = dict.fromkeys(xs, [0] * 3)
    print(a, b, c, d)


def calls(xs: list[str]) -> None:
    a = dict.fromkeys(xs, len(xs))
    print(a)


def arguments(xs: list[str]) -> None:
    a = dict.fromkeys(xs, 0, 1)
    b = dict.fromkeys()
    c = dict.fromkeys(xs, 0, default=1)
    print(a, b, c)


def key_types(xs: list[list[int]]) -> None:
    a = dict.fromkeys(xs, 0)
    print(a)


def main() -> None:
    no_value([])
    shared_values([])
    calls([])
    arguments([])
    key_types([])


if __name__ == "__main__":
    main()
