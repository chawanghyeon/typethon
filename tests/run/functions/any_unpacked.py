import json
from typing import Any


def load() -> Any:
    return json.loads(
        '{"a": {"b": [1, 2, {"c": "T"}]}, "n": 3, "s": "Text", "z": null, "p": [[1, "q"], [2, "r"]], "f": "4"}'
    )


def main() -> None:
    x = load()
    rows = [r for r in x["p"]]
    for i, (a, b) in enumerate(x["p"]):
        print(i, a, b)
    print([b for a, b in x["p"]], [a for a, _ in rows])
    for bad in ("s", "n", "a", "p"):
        try:
            a, b = x[bad]
            print(a, b)
        except (ValueError, TypeError) as e:
            print(type(e).__name__, e)
    try:
        for a, b in x["a"]["b"]:
            print(a, b)
    except TypeError as e:
        print(e)
    try:
        for a in x["n"]:
            print(a)
    except TypeError as e:
        print(e)


if __name__ == "__main__":
    main()
