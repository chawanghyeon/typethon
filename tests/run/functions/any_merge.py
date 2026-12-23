import copy
import json
from typing import Any


def merge(left: Any, right: Any) -> Any:
    if isinstance(left, dict) and isinstance(right, dict):
        out: dict[str, Any] = {}
        for key, value in left.items():
            out[key] = merge(value, right[key]) if key in right else copy.deepcopy(value)
        for key, value in right.items():
            if key not in left:
                out[key] = copy.deepcopy(value)
        return out
    return copy.deepcopy(right)


def cleaned(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: cleaned(child) for key, child in value.items() if child is not None}
    if isinstance(value, list):
        return [cleaned(item) for item in value if item is not None]
    return value


def main() -> None:
    base = json.loads('{"db": {"host": "a", "port": 1, "opts": {"tls": false}}, "tags": [1, 2], "name": "x"}')
    extra = json.loads('{"db": {"port": 2, "opts": {"tls": true, "ca": null}}, "tags": [3], "debug": {"on": 1}}')
    merged = merge(base, extra)
    print(merged)
    print(base, extra)
    merged["db"] = 1
    print(merged, cleaned(merge(base, extra)))
    print(cleaned(json.loads('[null, 1, [null, {"a": null, "b": "c"}], 2.5, true]')))


if __name__ == "__main__":
    main()
