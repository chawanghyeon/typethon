def mixed() -> list[int]:
    return [1, *["a"]]


def not_a_dict(xs: list[int]) -> dict[str, int]:
    return {**xs}


def not_iterable() -> list[int]:
    return [*3]


def dict_types(d: dict[str, int]) -> dict[str, int]:
    return {**d, 1: 2}


def two_stars(xs: list[int]) -> int:
    a, *b, *c = xs
    return a + len(b) + len(c)


def fixed_tuple(t: tuple[int, str, int]) -> int:
    first, *rest = t
    return first + len(rest)


def main() -> None:
    print(mixed(), not_a_dict([1]), not_iterable(), dict_types({"a": 1}), two_stars([1]), fixed_tuple((1, "a", 2)))


if __name__ == "__main__":
    main()
