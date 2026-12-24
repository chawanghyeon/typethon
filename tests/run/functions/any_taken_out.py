import copy
import json
from typing import Any


def load() -> Any:
    return json.loads('{"a": {"b": 1}, "c": {"d": 2}, "l": [{"q": 1}]}')


def main() -> None:
    node = load()
    part = node.pop("a")
    part["b"] = 2
    held = copy.deepcopy(node["c"])
    held["d"] = 3
    last = node["l"].pop()
    last["q"] = 9
    alone = load()["a"]
    alone["b"] = 7
    node["l"].append(last)
    more = dict(node["c"])
    more["e"] = 1
    for item in copy.deepcopy(node["l"]):
        print(item)
    for key in node["c"]:
        node["l"].append(key)
    print(part, held, alone, node, more)


if __name__ == "__main__":
    main()
