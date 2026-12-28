def picked(xs: list[int], at: int) -> int | None:
    return xs[at] if at < len(xs) else None


def zero(given: int | None) -> int:
    return 0 if given is None else given


def beside(given: int | None) -> list[int]:
    return [0, 1, 2] if given is None else [given]


def same(xs: list[int]) -> str:
    x = picked(xs, 0)
    if x == zero(x := picked(xs, 1)):
        return f"same {x}"
    return f"other {x}"


def chosen(xs: list[int]) -> str:
    x = picked(xs, 0)
    return f"same {x}" if x == zero(x := picked(xs, 1)) else f"other {x}"


def rounds(xs: list[int]) -> list[str]:
    seen: list[str] = []
    x = picked(xs, 0)
    at = 0
    while x in beside(x := picked(xs, at + 1)):
        at += 1
        seen.append(f"in {x}")
        if at > 3:
            break
    seen.append(f"end {x}")
    return seen


def left_out(xs: list[int]) -> str:
    x = picked(xs, 0)
    if x not in beside(x := picked(xs, 1)):
        return f"out {x}"
    return f"in {x}"


def main() -> None:
    for xs in [[0], [0, 0], [5, 5], [5, 6], [5]]:
        print(same(xs), chosen(xs))
    print(rounds([1]))
    print(rounds([1, 1, 2]))
    print(rounds([9, 3]))
    print(left_out([2]), left_out([2, 2]), left_out([2, 3]))


if __name__ == "__main__":
    main()
