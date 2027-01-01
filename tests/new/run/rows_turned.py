def main() -> None:
    xs, ys = map(list, zip(*[(1, 2), (3, 4)], strict=False))
    print(xs, ys)
    rows = [[1, 2], [3, 4]]
    turned = zip(*rows)
    for one in turned:
        print(one)
    ends = map(sum, zip(*rows))
    print(list(ends))


if __name__ == "__main__":
    main()
