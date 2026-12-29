import json


def walk(items):
    out = []

    def visit(node, depth):
        out.append((depth, node["name"]))
        for child in node.get("children", []):
            visit(child, depth + 1)

    for item in items:
        visit(item, 0)
    return out


def unused(items):
    out = []

    def show(item):
        print(item, len(out))

    for item in items:
        show(item)
    return len(items)


def main():
    tree = json.loads('[{"name": "a", "children": [{"name": "b"}, {"name": "c"}]}]')
    for depth, name in walk(tree):
        print(depth, name)
    print(unused(["x", "y"]))


if __name__ == "__main__":
    main()
