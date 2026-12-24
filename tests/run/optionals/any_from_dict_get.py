from typing import Any

from typethon import own


class Box:
    def __init__(self, data: own[dict[str, Any]]) -> None:
        self.data: dict[str, Any] = data
        self.last: Any | None = None

    def kind(self) -> str:
        if self.last is None:
            return "none"
        if isinstance(self.last, str) and len(self.last) > 2:
            return "text " + self.last
        return "other"


def pick(a: dict[str, Any], k: str) -> str:
    v = a.get(k)
    if v is not None and isinstance(v, list) and v:
        return f"list of {len(v)}"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f"number {v}"
    if not isinstance(v, str):
        return "no text"
    return v.upper()


def loose(a: dict[str, Any]) -> bool:
    w: Any = a.get("y")
    return w is None


def whole(x: int | None, y: int) -> int | None:
    before: int | None = x
    n: int = y
    return before if before is not None else n


def main() -> None:
    data: dict[str, Any] = {"a": [1, 2], "b": 2.5, "c": True, "d": "xy", "e": None}
    print([pick(data, k) for k in ["a", "b", "c", "d", "e", "f"]])
    b = Box(data)
    print(b.kind(), len(b.data))
    b.last = "abc"
    print(b.kind())
    b.last = None
    print(b.kind(), loose({}), loose({"y": None}), loose({"y": 0}), whole(None, 3))


if __name__ == "__main__":
    main()
