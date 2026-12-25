import copy
import json
from typing import Any


def plans(card: dict[str, Any]) -> list[Any]:
    found: list[Any] = list(copy.deepcopy(card["plans"]).values())
    found.append("last")
    return found


def main() -> None:
    card: dict[str, Any] = json.loads('{"plans": {"a": {"n": 1}, "b": [2, 3]}}')
    print(plans(card), card)


if __name__ == "__main__":
    main()
