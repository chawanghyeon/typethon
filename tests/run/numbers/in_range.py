def main() -> None:
    n = int("5")
    low = -4
    wanted: int | None = None
    print(n in range(1, 10), n not in range(6, 9), n in range(0, 10, 2), n in range(3))
    print(low in range(5, -6, -3), low in range(n, low, -1), wanted in range(3), wanted not in range(3))
    try:
        print(n in range(0, 9, n - 5))
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
