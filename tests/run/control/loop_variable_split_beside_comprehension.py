def main() -> None:
    xs = [1, 2]
    names = ["a", "b"]
    for x in xs:
        print(x + 1)
    for x in names:
        print(x + "!")
    ys = [x * 2 for x in xs]
    print(ys)


if __name__ == "__main__":
    main()
