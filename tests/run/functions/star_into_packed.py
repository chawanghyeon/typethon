def total(*parts: int) -> int:
    n = 0
    for p in parts:
        n += p
    return n


def main() -> None:
    xs = [1, 2]
    print(total(*xs), total(1, *xs), total(*(3, 4)))
    print(total(*[5, 6]))
    print(total(*[x * 2 for x in xs]), total(*(x for x in xs)))


if __name__ == "__main__":
    main()
