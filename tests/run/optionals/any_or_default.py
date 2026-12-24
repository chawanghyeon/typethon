from typing import Any


class Box:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __len__(self) -> int:
        return self.n


def boxes(b: Box | None, m: str | None) -> str:
    if b:
        return f"box {b.n}"
    if not b:
        return "none" if b is None else "empty"
    return "?"


def host(m: str | None) -> bool:
    return bool(m) and m.strip() in ("a", "b")


def f(d: dict[str, Any], name: str | None, xs: list[int] | None) -> None:
    a = d.get("a") or {}
    b = d.get("b") or []
    c = d.get("c") or "x"
    e = name or "none"
    g = xs or []
    print(a, b, c, e, g)
    if d.get("a"):
        print("a")
    if d["b"]:
        print("b")
    if name and name.lower() == "k":
        print(name)
    print(bool(name and name.lower() == "k"))


def main() -> None:
    print(boxes(None, None), boxes(Box(0), None), boxes(Box(2), None), host(None), host(" a"), host("c"))
    f({"a": {}, "b": [1], "c": ""}, None, None)
    f({"a": {"q": 1}, "b": [], "c": "hi"}, "K", [1])


if __name__ == "__main__":
    main()
