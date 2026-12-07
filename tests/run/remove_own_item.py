def main() -> None:
    names = ["b", "a", "b"]
    names.remove(names[0])
    pairs = [(1, "x"), (2, "y"), (1, "x")]
    pairs.remove(pairs[2])
    print(names, pairs)


if __name__ == "__main__":
    main()
