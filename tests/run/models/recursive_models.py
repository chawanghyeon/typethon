from pydantic import BaseModel, ValidationError


class Node(BaseModel):
    name: str
    children: list["Node"] = []
    parent: "Node | None" = None


class Tree(BaseModel):
    root: Node
    labels: dict[str, "Tree"] = {}


def depth(text: str) -> str:
    try:
        Node.model_validate_json(text)
        return "read"
    except ValidationError as e:
        return str(e).splitlines()[0]


def main() -> None:
    leaf = Node(name="leaf")
    top = Node(name="top", children=[leaf, Node(name="mid", children=[Node(name="deep")])])
    print(repr(top))
    print(top.model_dump_json())
    print(top.model_dump_json(exclude_none=True, indent=2))
    again = Node.model_validate_json(top.model_dump_json())
    print(again == top, len(again.children), again.children[1].children[0].name)
    tree = Tree(root=top, labels={"a": Tree(root=Node(name="other"))})
    print(tree.model_dump_json())
    try:
        Node.model_validate_json('{"name": "x", "children": [{"name": 1}], "parent": {"name": "p", "parent": 3}}')
    except ValidationError as e:
        print(e)
    text = '{"name": "n"}'
    for _ in range(5):
        text = '{"name": "n", "children": [' + text + "]}"
    print(depth(text))


if __name__ == "__main__":
    main()
