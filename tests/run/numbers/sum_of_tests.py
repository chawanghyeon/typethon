def main() -> None:
    xs = [1, 5, 7]
    n = 3 > 2
    print(n, sum(x > 3 for x in xs), sum([x > 3 for x in xs]))
    fl = [x > 3 for x in xs]
    print(sum(fl), sum(fl, 2), sum((True, False, True)), sum({True, False}))


if __name__ == "__main__":
    main()
