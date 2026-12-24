Tree = dict[str, "Tree"]
Partial = dict[str, "Partial"] | list["Partial"] | str | int


def size(tree: Tree) -> int:
    return len(tree)


def shown(value: Partial) -> str:
    return str(value)


def main() -> None:
    print("done")


if __name__ == "__main__":
    main()
