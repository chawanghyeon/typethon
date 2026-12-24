import json
from typing import Any


def main() -> None:
    x = json.loads('{"a": {"b": [1]}, "s": "t"}')
    x.setdefault("rows", []).append(3)
    x.setdefault("rows", []).append(4)
    x["a"].setdefault("deep", {}).setdefault("er", []).append({"k": 1})
    x["a"]["deep"].setdefault("er", [])[0]["k"] = 2
    x.setdefault("n", 5)
    held = x.setdefault("m", {"z": 1})
    print(held, x)
    try:
        x["s"].setdefault("a", [])
    except AttributeError as e:
        print(e)
    try:
        x["s"].setdefault("a", []).append(1)
    except AttributeError as e:
        print(e)
    typed: dict[str, Any] = {"q": {"w": []}}
    typed.setdefault("e", []).append(1)
    typed["q"].setdefault("w", []).append(2)
    typed["q"].setdefault("v", {})["u"] = [True]  # type: ignore
    print(typed)


if __name__ == "__main__":
    main()
