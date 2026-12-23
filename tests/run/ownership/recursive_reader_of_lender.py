from dataclasses import dataclass, field

from typethon import borrow, inout


@dataclass
class Value:
    text: str = ""
    members: dict[str, "Value"] = field(default_factory=dict)


@dataclass
class Node:
    kind: str
    path: list[str]
    body: list["Node"] = field(default_factory=list)


def lookup(value: Value, path: list[str], start: int) -> borrow[Value | None]:
    if start == len(path):
        return value
    if path[start] in value.members:
        return lookup(value.members[path[start]], path, start + 1)
    return None


def render(nodes: list[Node], root: Value, out: inout[list[str]]) -> None:
    for node in nodes:
        found = lookup(root, node.path, 0)
        if node.kind == "if":
            if found is not None:
                render(node.body, root, out)
        elif found is not None:
            out.append(found.text)


def pages(nodes: list[Node], root: inout[Value]) -> list[str]:
    out: list[str] = []
    for i in range(3):
        render(nodes, root, out)
        root.members["page"] = Value(str(i))
    return out


def main() -> None:
    root = Value("top", {"a": Value("one", {"b": Value("two")})})
    inner = [Node("text", ["a", "b"]), Node("text", ["page"])]
    nodes = [Node("text", []), Node("if", ["a"], inner), Node("if", ["c"], [Node("text", ["a"])])]
    print(pages(nodes, root), root.members["page"].text)


if __name__ == "__main__":
    main()
