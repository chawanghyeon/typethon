import re


class Node:
    def __init__(self, value: int, after: "Node | None") -> None:
        self.value: int = value
        self.after: Node | None = after


def second(node: Node) -> int:
    return node.after.value


def parsed(text: str) -> int:
    m = re.fullmatch(r"(\d+)-(\d+)?", text)
    print(m.group(1), m.group(2))
    if text and m.group(2) == "2":
        return int(m.group(2)) + int(m.group(1))
    return 0


def main() -> None:
    print(second(Node(1, Node(2, None))), parsed("1-2"))
    found = [re.match("a", w).group() for w in ["a"]]
    print(found)


if __name__ == "__main__":
    main()
