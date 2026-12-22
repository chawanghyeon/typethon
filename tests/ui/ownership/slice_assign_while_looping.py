def main() -> None:
    xs = [1, 2, 3]
    for x in xs:
        xs[1:] = [x]
        del xs[:1]
    print(xs)


if __name__ == "__main__":
    main()
