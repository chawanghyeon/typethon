def main() -> None:
    xs = [1, 2]
    pair = (1, "a")
    xs.extend(pair)
    xs.extend(5)
    xs.extend({"a": 1})
    xs += {"a": 1}
    xs.index(1, "a")
    xs.index(1, 0, 2, 3)
    ys = [[1]]
    ys.extend([i] for i in range(2))
    for i in range(2):
        ys += range(i)
    print(xs, ys)


if __name__ == "__main__":
    main()
