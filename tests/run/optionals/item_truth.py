import json
from typing import Any


class Box:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __len__(self) -> int:
        return self.n


def main() -> None:
    blogs: list[dict[str, Any]] = json.loads('[{"x": 1, "y": true}, {"x": 0, "y": ""}, {"y": null}]')
    rows = [{"p": b.get("y"), "q": b.get("x")} for b in blogs]
    print(["a" if r["p"] else "b" for r in rows], [1 for r in rows if r["q"]])
    for r in rows:
        if r["p"]:
            print(r["p"], not r["q"])
    boxes: dict[str, Box | None] = {"a": Box(1), "b": Box(0), "c": None}
    held: list[Box | None] = [Box(2), None, Box(0)]
    for k in ("a", "b", "c"):
        print(k, "full" if boxes[k] else "empty", not boxes[k])
    for i in range(3):
        if held[i]:
            print(i)
    print(len(boxes), len(held))


if __name__ == "__main__":
    main()
