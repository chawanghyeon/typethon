from decimal import Decimal

MOVES: dict[tuple[str, int], str] = {("a", 1): "x", ("b", 2): "y"}


def main() -> None:
    print(sorted(name for name, step in MOVES if step > 1))
    for name, step in MOVES:
        print(name, step)
    for name, step in reversed(MOVES):
        print(name, step)
    lines = {"a": (2, Decimal("1.5")), "b": (1, Decimal(3))}
    print(sum((count * price for count, price in lines.values()), Decimal(0)))
    del lines["a"]
    for count, price in lines.values():
        print(count, price)
    kept = {"a": [1, 2], "b": [3, 4]}
    for one, two in kept.values():
        print(one, two)
    names = {("x", "y"): 1, ("z", "w"): 2}
    del names[("x", "y")]
    print([f"{a}{b}" for a, b in names], {b for _, b in names.keys()})
    try:
        for one, two in {"a": [1, 2, 3]}.values():
            print(one, two)
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
