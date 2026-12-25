import json
from typing import Any


def f(x: bool | None, y: bool, z: bool | str) -> None:
    print(x is False, x is True, y is False, y is not True, z is False)
    if x is False:
        print("no")
    if not isinstance(z, bool):
        print(z.upper())


def main() -> None:
    f(None, True, "a")
    f(False, False, False)
    d: Any = json.loads('{"a": false, "b": 0}')
    print(d["a"] is False, d["b"] is False, d.get("c") is not False)


if __name__ == "__main__":
    main()
