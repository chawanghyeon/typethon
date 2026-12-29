import json
from typing import Any


def main() -> None:
    pairs: list[tuple[str, Any]] = [("a", 1), ("b", [2])]
    for name, n in reversed(pairs):
        print(name, n)
    layers: list[tuple[str, dict[str, Any]]] = [("a", {"x": 1}), ("b", {})]
    for title, layer in reversed(layers):
        if "x" in layer:
            print(title, layer["x"])
    found: Any = json.loads('[["a", 1], ["b", [2]]]')
    for name, n in reversed(found):
        print(name, n)


if __name__ == "__main__":
    main()
