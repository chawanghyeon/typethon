def total(*xs: int) -> int:
    return sum(xs)


def joined(first: str, *rest: str, sep: str = ",") -> str:
    out = first
    for one in rest:
        out += sep + one
    return out


def main() -> None:
    print(total(), total(1), total(1, 2, 3))
    print(joined("a"), joined("a", "b", "c"), joined("a", "b", sep="-"))
    xs = [4, 5]
    print(total(*xs), total(1, *xs))


if __name__ == "__main__":
    main()
