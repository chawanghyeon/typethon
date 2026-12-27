from collections.abc import Iterator


def loud(x: int) -> int:
    print("item", x)
    return x


def flag(b: bool) -> bool:
    print("flag", b)
    return b


def given(xs: list[int]) -> list[int]:
    print("given", len(xs))
    return xs[:]


def drawn(xs: list[int]) -> Iterator[int]:
    for x in xs:
        yield loud(x)


def refuse() -> bool:
    raise ValueError("no order")


def by_key(xs: list[int]) -> None:
    print(sorted(xs, key=loud, reverse=flag(True)))
    print(sorted(xs, reverse=flag(True), key=loud))
    print(sorted(given(xs), key=loud, reverse=flag(True)))
    print(sorted(drawn(xs), key=loud, reverse=flag(True)))
    print(sorted((loud(x) for x in xs), key=lambda x: -x, reverse=flag(False)))
    print(sorted([loud(x) for x in xs], key=lambda x: -x, reverse=flag(False)))


def by_value(xs: list[int]) -> None:
    print(sorted((loud(x) for x in xs), reverse=flag(False)))
    print(sorted([loud(x) for x in xs], reverse=flag(True)))
    print(sorted(drawn(xs), reverse=flag(True)))
    print(sorted(list(drawn(xs)), reverse=flag(True)))
    print(sorted((loud(x) for x in given(xs)), reverse=False))
    print(sorted((loud(n) for n, _ in {5: 1, 4: 2}.items()), reverse=flag(False)))


def main() -> None:
    xs = [2, 3, 1]
    by_key(xs)
    by_value(xs)
    xs.sort(key=lambda x: -loud(x), reverse=flag(True))
    print(xs)
    for n in range(2):
        xs.sort(key=loud, reverse=flag(n == 0))
        print(xs)
    try:
        print(sorted(xs, key=loud, reverse=refuse()))
    except ValueError as e:
        print(e, xs)
    try:
        xs.sort(key=loud, reverse=refuse())
    except ValueError as e:
        print(e, xs)


if __name__ == "__main__":
    main()
