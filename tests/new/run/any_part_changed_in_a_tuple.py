from collections import ChainMap
from typing import Any


def main() -> None:
    data: Any = {"rows": [(1, [2], {"a": (4, [])})]}
    data["rows"][0][1].append(3)
    data["rows"][0][2]["b"] = 1
    data["rows"][0][2]["a"][1].append(7)
    data["rows"][0][1].append(5)
    print(data)
    try:
        data["rows"][0][0] = 5
    except TypeError as error:
        print(error)
    try:
        data["rows"][0][0] = 1
    except TypeError as error:
        print(error)
    try:
        del data["rows"][0][0]
    except TypeError as error:
        print(error)
    print(data)
    m = ChainMap({"a": "1"}, {"b": "2"})
    print(m.pop("a", "0"), m.pop("b", "none"), m.pop("b", None))


if __name__ == "__main__":
    main()
