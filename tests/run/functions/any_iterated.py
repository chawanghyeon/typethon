import json
from typing import Any


def main() -> None:
    found: Any = json.loads('[{"a": 1}, {"b": [1, 2]}, "x"]')
    for item in found:
        print(item)
    for key in json.loads('{"k": 1, "j": [2]}'):
        print(key)
    print([len(x) for x in found])


if __name__ == "__main__":
    main()
