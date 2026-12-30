class Node:
    def __init__(self, name: str) -> None:
        self.name: str = name


def size(x: str | None) -> int:
    return 0 if x is None else len(x)


def main() -> None:
    for x in ("one", None):
        print(size(x))
    print([size(x) for x in ("b", None, "cc")])
    row = ["a", None, "b"]
    row[1] = "z"
    print(row, row[0], sum(size(x) for x in row))
    seen = {1: [1], 2: None}
    for k, v in seen.items():
        print(k, 0 if v is None else len(v))
    nodes = [Node("x"), None]
    print([None if n is None else n.name for n in nodes])
    print([[1, None], [None, 2], [3, 4]], {1: "a", 2: None})
    print(sorted([1, None, 3], key=lambda n: n or 9))
    if "a" in ["a", None]:
        print("in")
    print(["a", None] == [None, "a"])


if __name__ == "__main__":
    main()
