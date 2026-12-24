import json
from typing import Any


def load() -> Any:
    return json.loads(
        '{"a": {"b": [1, 2, {"c": "T"}]}, "n": 3, "s": "Text", "z": null, "p": [[1, "q"], [2, "r"]], "f": "4"}'
    )


def fails() -> None:
    x = load()
    for change in range(8):
        try:
            if change == 0:
                x["a"]["nope"]["b"] = 1
            elif change == 1:
                x["a"]["b"][9]["b"] = 1
            elif change == 2:
                x["s"][0]["b"] = 1
            elif change == 3:
                x["a"]["b"][0]["b"] = 1
            elif change == 4:
                x["a"].append(1)
            elif change == 5:
                x["a"]["b"].pop(7)
            elif change == 6:
                del x["a"]["b"][2]["q"]
            else:
                x["p"].remove("no")
        except (KeyError, TypeError, IndexError, AttributeError, ValueError) as e:
            print(change, type(e).__name__, e)
    print(x)


def changes() -> None:
    x = load()
    try:
        x["a"].pop("no")
    except KeyError as e:
        print(e)
    x["a"]["b"].pop()
    x["a"]["b"].insert(0, {"deep": [1]})
    x["a"]["b"].insert(-1, "m")
    x["a"]["b"].insert(99, "z")
    x["a"]["b"][0]["deep"].extend(["p", 2.5])
    print(x["a"]["b"].pop(1), x["a"].pop("none", None), x["p"].pop(0))
    x["a"]["b"].reverse()
    x["a"].setdefault("new", [])
    x["a"]["new"].append(x["a"]["b"][0])
    x["a"].update({"u": 1})
    del x["a"]["b"][0]
    x["p"].clear()
    print(x)


def main() -> None:
    fails()
    changes()


if __name__ == "__main__":
    main()
