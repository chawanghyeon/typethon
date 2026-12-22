def main() -> None:
    names = frozenset({"a", "b"})
    names.add("c")
    print(names)


if __name__ == "__main__":
    main()
