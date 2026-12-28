from collections.abc import Iterator
from typing import TypedDict


class Pair(TypedDict):
    a: int | str
    b: int | str


def turns(count: int) -> Iterator[str]:
    p: Pair = {"a": 1, "b": "a second value that lives on the heap"}
    if isinstance(p["a"], int) and isinstance(p["b"], str):
        for i in range(count):
            yield f"{i} {p['a']} {p['b']}"
            p["a"], p["b"] = p["b"], p["a"]
        yield f"end {p['a']} {p['b']}"


def main() -> None:
    for count in range(3):
        for line in turns(count):
            print(line)
    for line in turns(5):
        if line.startswith("3"):
            print("stop", line)
            break


if __name__ == "__main__":
    main()
