from dataclasses import dataclass, field


@dataclass
class Node:
    name: str
    size: int = 0
    children: list["Node"] = field(default_factory=list)


def walk(root: Node) -> list[tuple[int, str]]:
    out = []

    def visit(node: Node, depth: int) -> None:
        out.append((depth, node.name))
        for child in node.children:
            visit(child, depth + 1)

    visit(root, 0)
    return out


def grouped(root: Node) -> dict[int, list[str]]:
    groups = {}
    seen = set()

    def add(node: Node) -> None:
        if node.name in seen:
            return
        seen.add(node.name)
        groups.setdefault(node.size, []).append(node.name)
        for child in node.children:
            add(child)

    add(root)
    print(sorted(seen))
    return groups


def counted(words: list[str]) -> dict[str, int]:
    counts = {}

    def bump(word: str) -> None:
        counts[word] = counts.get(word, 0) + 1

    for word in words:
        bump(word)
    counts["all"] = len(words)
    return counts


def reported(values: list[int]) -> list[str]:
    errors = []

    def check(ok: bool, text: str) -> None:
        if not ok:
            errors.append(text)

    check(len(values) > 2, "too short")
    for value in values:
        check(value > 0, f"{value} is not positive")
    if errors:
        errors.append(f"{len(errors)} problems")
    return errors


def main() -> None:
    leaves = [Node("b", 1), Node("c", 2, [Node("d", 1), Node("b", 3)])]
    root = Node("a", 2, leaves)
    print(walk(root))
    print(grouped(root))
    print(counted(["x", "y", "x"]))
    print(reported([1, -2]), reported([1, 2, 3]))


if __name__ == "__main__":
    main()
