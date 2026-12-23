import json
from typing import Any


def pretty(value: Any, depth: int) -> str:  # noqa: PLR0911
    pad = "  " * depth
    if isinstance(value, dict):
        if len(value) == 0:
            return "{}"
        lines = [f"{pad}  {key}: {pretty(child, depth + 1)}" for key, child in value.items()]
        return "{\n" + "\n".join(lines) + "\n" + pad + "}"
    if isinstance(value, list):
        return "[" + ", ".join([pretty(item, depth) for item in value]) + "]"
    if isinstance(value, str):
        return "'" + value + "'"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if value is None:
        return "-"
    return str(value)


def main() -> None:
    text = '{"name": "pen", "price": 1.50, "count": 3, "on": true, "off": false, "note": null, "empty": {}, '
    print(pretty(json.loads(text + '"rows": [[1, 2], [3.0, "é"]], "size": {"w": {"cm": 1}}}'), 0))
    print(pretty(None, 0), pretty([], 0), pretty("text", 0), pretty(-1e20, 0))


if __name__ == "__main__":
    main()
