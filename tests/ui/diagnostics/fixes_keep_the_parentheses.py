import copy
from typing import Any


class Options:
    def __init__(self, base: int) -> None:
        self.base: int = base


def width(opts: Options) -> int:
    return getattr(opts, "scale", opts.base + 1) * 10


def left(opts: Options) -> int:
    return 100 - getattr(opts, "used", opts.base - 1)


def doubled(a: int, b: int) -> int:
    return copy.copy(a + b) * 2


def limit(short: bool, most: int | None = None) -> int:
    if most is None:
        most = 3 if short else 30
    return most


def checked(name: str, values: list[int]) -> dict[str, Any]:
    result: dict[str, Any] = {"name": name, "ok": True, "big": False}
    for value in values:
        result["ok"] &= value > 3
        result["big"] |= value > 50
    return result


def main() -> None:
    opts = Options(4)
    print(width(opts), left(opts), doubled(3, 4))
    print(limit(True), limit(False), limit(True, 7), limit(False, 8))
    for row in (checked("a", [5, 9]), checked("b", [5, 2]), checked("c", [60, 7])):
        print(row["name"], row["ok"], row["big"])


if __name__ == "__main__":
    main()
