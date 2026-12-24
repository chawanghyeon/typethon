def main() -> None:
    names = ["a", "b"]
    sizes = [1, 2]
    for (i, name), size in zip(enumerate(names), sizes):
        print(i, name, size)


if __name__ == "__main__":
    main()
