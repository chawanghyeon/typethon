def steps(a: int, b: int, c: int) -> int:
    return len(range(a, b, c))


def main() -> None:
    for a, b, c in [(0, 10, 3), (10, 0, -3), (0, 0, 1), (5, 1, 1), (1, 5, -1), (-7, 8, 5), (3, 4, 100)]:
        print(steps(a, b, c), len(range(a, b)), len(range(b)))
    print(len(range(3)), len(range(2, 9)), len(range(9, 2, -2)))
    try:
        print(steps(1, 2, 0))
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
