import json

Json = dict[str, "Json"] | list["Json"] | str | int | float | bool | None


def leaves(node: Json) -> int:
    if isinstance(node, dict):
        return sum([leaves(value) for value in node.values()])
    if isinstance(node, list):
        return sum([leaves(value) for value in node])
    return 1


def total(node: Json) -> int:
    if isinstance(node, bool):
        return 0
    if isinstance(node, int):
        return node
    if isinstance(node, list):
        return sum([total(value) for value in node])
    if isinstance(node, dict):
        return sum([total(value) for value in node.values()])
    return 0


def read(text: str) -> Json:
    return json.loads(text)


def main() -> None:
    doc = read('{"a": [1, 2.5, null], "b": {"c": true, "d": "x"}, "n": 4}')
    print(leaves(doc), total(doc))
    print(doc)
    made: Json = {"xs": [1, 2, 3], "name": "é", "none": None}
    print(leaves(made), total(made), json.dumps(made))
    print(leaves([]), leaves(None), total(7))


if __name__ == "__main__":
    main()
