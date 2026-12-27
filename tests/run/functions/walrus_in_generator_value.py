def outer() -> int:
    best = 0

    def look(xs: list[int]) -> None:
        nonlocal best
        larger = ((best := x) for x in xs if x > best)
        print(list(larger))

    look([3, 1, 4, 1, 5])
    return best


def main() -> None:
    last = 0
    squares = ((last := x) * x for x in [1, 2, 3])
    print(list(squares))
    print("last", last)
    held = -1
    for y in ((held := a) + b for a in [10, 20] for b in [1, 2]):
        print(y)
    print("held", held)
    total = 0
    sums = (total := total + x for x in [4, 5, 6])
    print(next(sums), next(sums))
    print("total", total)
    own = ((n := x + 1) * n for x in [1, 2])
    print(list(own))
    print(outer())


if __name__ == "__main__":
    main()
