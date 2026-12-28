from typing import TypedDict

Node = TypedDict("Node", {"__typename": str, "id": int})
Rule = TypedDict("Rule", {"from": str, "to": str})


class Leaf(TypedDict):
    __kind: str
    size: int


def main() -> None:
    leaf: Leaf = {"__kind": "oak", "size": 3}
    print(leaf)


if __name__ == "__main__":
    main()
