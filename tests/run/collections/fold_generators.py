def main() -> None:
    xs = [3, -1, 4, 1, 5]
    words = ["pear", "fig", "banana"]
    print(sum(x * x for x in xs), sum((x for x in xs), 100), sum(x for x in xs if x > 10))
    print(sum((x / 10 for x in xs), 0.0), sum((0.1 for _ in range(10)), 0.0), sum([1e100, 1.0, -1e100], 0.0))
    print(min(x - 2 for x in xs), max(abs(x) for x in xs), min(w.upper() for w in words), max(w[1:] for w in words))
    print(max((x for x in xs if x > 10), default=-1), min((w for w in words if w), default="none"))
    print(min((w for w in words if len(w) > 9), default="none"), any(x > 4 for x in xs), all(x > -2 for x in xs))
    print(min(float(x) for x in xs), max(len(w) for w in {"a": 1, "bcd": 2}), sum(ord(c) for c in "ab"))
    try:
        print(max(x for x in xs if x > 10))
    except ValueError as err:
        print("empty:", err)
    try:
        print(min(w for w in words if w == ""))
    except ValueError as err:
        print("empty:", err)


if __name__ == "__main__":
    main()
