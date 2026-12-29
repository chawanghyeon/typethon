def main() -> None:
    a, b = map(int, "3:4".split(":"))
    w, h = map(int, "3x4".split("x", 1))
    xs = ["b", "ab"]
    print(a + b, w * h)
    print(next(filter(lambda s: "a" in s, xs)))
    print(next(map(str.upper, xs), "none"), next(filter(None, [0, 3]), 9))
    print(next(filter(lambda s: "z" in s, xs), None))


if __name__ == "__main__":
    main()
