from typing import Any


def f(a: dict[str, Any]) -> int:
    w = a.get("y")
    if isinstance(w, dict):
        return len(w)
    print(w is None, w)
    return len(w) if isinstance(w, str) else 0


def g(a: dict[str, Any]) -> int:
    w: Any | None = a.get("y")
    if w is None:
        return -1
    n: int = w
    return n


def main() -> None:
    print(f({"y": {"k": 1}}), f({"y": "abc"}), f({}), f({"y": None}), g({}), g({"y": 3}), g({"y": None}))


if __name__ == "__main__":
    main()
