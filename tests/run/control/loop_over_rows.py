def main() -> None:
    for x in ("a", "b"):
        print(x)
    for a, b in ((1, "x"), (2, "y")):
        print(a, b)
    print([a * 2 for a, _ in ((1, "x"), (2, "y"))])
    for i, (a, b) in enumerate(((1, "x"), (2, "y"))):
        print(i, a, b)


if __name__ == "__main__":
    main()
