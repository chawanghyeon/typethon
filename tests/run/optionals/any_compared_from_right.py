import json
from typing import Any


class P:
    def __init__(self) -> None:
        self.name: str = "x"
        self.tags: list[str] = ["a"]
        self.n: int | None = None


def texts() -> list[str]:
    return ["a"]


def main() -> None:
    d: dict[str, Any] = json.loads('{"a": "x", "n": 3, "f": 3.0, "l": ["a"], "z": null, "b": true}')
    old = d["a"]
    new: str = "x"
    p = P()
    print(new == old, old == new, new == d["a"], old != new, new != old, "x" == old)
    print(new == d.get("a", ""), p.name == old, p.name + "" == d["a"])
    print(3 == d["n"], 3.0 == d["n"], len(new) == d["n"], 3 == d["f"], (1 > 0) == d["b"], 1 == d["b"])
    print(p.tags == d["l"], texts() == d["l"], ["a"] == d["l"], {"a": 1} == d["a"])
    print(p.n == d["z"], p.n == d["n"], p.tags, p.name, (new or "y") == old)
    print([k for k in ("x", "y") if k == old])


if __name__ == "__main__":
    main()
