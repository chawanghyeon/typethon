import json
from typing import Any


def main() -> None:
    for text in ('{"a": 1}', '[["a", 1], ["b", [2]]]', "[1]", "[[1]]", "5", '["ab", "cd"]', "null"):
        x: Any = json.loads(text)
        try:
            y = dict(x)
            y["z"] = 1
            print(y, x)
        except (TypeError, ValueError) as e:
            print(type(e).__name__, e)


if __name__ == "__main__":
    main()
