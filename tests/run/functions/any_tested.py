import json
from typing import Any


def load() -> Any:
    return json.loads(
        '{"a": {"b": [1, 2, {"c": "T"}]}, "n": 3, "s": "Text", "z": null, "p": [[1, "q"], [2, "r"]], "f": "4"}'
    )


def main() -> None:
    x = load()
    print("b" in x["a"], len(x["p"]), list(x["a"]), sorted(x["a"].keys()), x["n"] is True, bool(x["n"]))


if __name__ == "__main__":
    main()
