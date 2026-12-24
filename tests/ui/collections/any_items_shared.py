import json
from typing import Any


def main() -> None:
    d: dict[str, Any] = json.loads('{"a": {"b": 1}, "c": [1]}')
    out: list[Any] = []
    for v in d.values():
        out.append(v)
    d["a"]["b"] = 2
    print(out)


def other(xs: list[Any]) -> None:
    ys = list(xs)
    d = {"k": xs[0]}
    e = dict(d)
    d["z"] = 1
    d["k"]["m"] = 1
    print(ys, e)


if __name__ == "__main__":
    main()
