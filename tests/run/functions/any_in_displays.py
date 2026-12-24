import json
from typing import Any


def load() -> Any:
    return json.loads(
        '{"a": {"b": [1, 2, {"c": "T"}]}, "n": 3, "s": "Text", "z": null, "p": [[1, "q"], [2, "r"]], "f": "4"}'
    )


def table() -> dict[str, Any]:
    x: dict[str, Any] = load()
    return x


def main() -> None:
    x = load()
    d = table()
    node = {"settings": d.get("a", {}), "name": d.get("s"), "l": x.get("p", [])}
    print(node)


if __name__ == "__main__":
    main()
