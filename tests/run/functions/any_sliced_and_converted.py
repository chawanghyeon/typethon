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
    print(x["p"][::-1], x["s"][1:3], x["s"][-2:], x["s"][::2], d["p"][1:], d["s"][:-1], x["s"][5:9] == "")
    for v in ("s", "z", "a"):
        for f in range(2):
            try:
                print(str(int(x[v])) if f else str(float(x[v])))
            except (ValueError, TypeError) as e:
                print(type(e).__name__, e)
    print(int(x["f"]) + int(2.9), float(x["f"]), int(json.loads("true")), int(json.loads("-7.9")))
    print(x["n"] is not True, x["n"] is False, json.loads("true") is True, json.loads("false") is False)
    print(x["p"].count([1, "q"]), x["s"].count("e"))


if __name__ == "__main__":
    main()
