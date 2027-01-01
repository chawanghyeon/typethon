import json
from typing import Any

import tinypkg


def told(x: Any) -> str:
    return f"{x}"


def main() -> None:
    d: dict[str, Any] = tinypkg.table()
    print(d, d["a"])
    x: Any = tinypkg.apply(lambda: [1, 2.5])
    print(x, x[1])
    print(tinypkg.names({"a": {1}, "b": (tinypkg.box(1), None), "c": [1, "x"]}))
    shape: dict[str, Any] = {"n": 1, "xs": [1, None, True], "t": {"u": 2.5}}
    print(tinypkg.size(shape.copy()), tinypkg.names(shape.copy()))
    back: Any = tinypkg.apply(told, shape)
    print(back)
    y: Any = json.loads('{"k": [1, 2]}')
    print(tinypkg.names(y, y["k"]))
    print(tinypkg.told(told))
