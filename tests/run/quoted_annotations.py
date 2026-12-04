from dataclasses import dataclass


@dataclass
class Tree:
    label: str
    kids: list["Tree"]
    parent_name: "str | None"


def size(t: "Tree") -> "int":
    return 1 + sum(size(k) for k in t.kids)


def main() -> None:
    t = Tree("a", [Tree("b", [], "a")], None)
    print(size(t), t)


if __name__ == "__main__":
    main()
