from typing import Any


def corner(nodes: list[dict[str, Any]]) -> list[float]:
    top = max(n.get("position", [0, 0])[0] for n in nodes)
    low = max(0, nodes[0]["n"])
    return [top, low]


def main() -> None:
    print(corner([{"position": [1, 2], "n": 3}]))


if __name__ == "__main__":
    main()
