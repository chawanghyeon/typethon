def main() -> None:
    pairs = [("k" + str(1), "x"), ("q" + str(2), "y")]
    for a, b in pairs:
        print(a, b)
    for i, (a, b) in enumerate(pairs):
        print(i, a, b)
    for (a, b), c in [(("m", "n"), "o")]:
        print(a, b, c)


if __name__ == "__main__":
    main()
